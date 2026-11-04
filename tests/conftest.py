from __future__ import annotations

import json
from datetime import datetime, timezone
from pathlib import Path

import pytest

from hr_job_alerts.config import load_settings
from hr_job_alerts.models import RawPosting
from hr_job_alerts.notify.telegram import NotifyError
from hr_job_alerts.pipeline.poll import Services
from hr_job_alerts.sources.base import FetchPlan, Source, SourceError
from hr_job_alerts.sources.indeed import IndeedJobSpySource
from hr_job_alerts.sources.linkedin import LinkedInApifySource
from hr_job_alerts.storage import db
from hr_job_alerts.titles import TitleRules

ROOT = Path(__file__).resolve().parent.parent
FIXTURE = ROOT / "tests" / "fixtures" / "linkedin_apify_items.json"
INDEED_FIXTURE = ROOT / "tests" / "fixtures" / "indeed_records.json"
MON_NOON = datetime(2026, 11, 2, 12, 0, tzinfo=timezone.utc)   # Monday 13:00 in Casablanca (UTC+1)


def utc(*a):
    return datetime(*a, tzinfo=timezone.utc)


@pytest.fixture
def items():
    return json.loads(FIXTURE.read_text(encoding="utf-8"))


@pytest.fixture
def indeed_records():
    """Real Indeed Morocco records saved on 2026-11-04 (allowlisted fields only: no description, no email)."""
    return json.loads(INDEED_FIXTURE.read_text(encoding="utf-8"))


@pytest.fixture
def settings(tmp_path):
    return load_settings(ROOT / "config", tmp_path / "data")


@pytest.fixture
def titles(settings):
    return TitleRules.from_settings(settings.search)


@pytest.fixture
def con(settings):
    c = db.connect(settings.db_path)
    yield c
    c.close()


class FakeNotifier:
    def __init__(self, fail_after: int | None = None, permanent=False):
        self.sent: list[str] = []
        self.fail_after, self.permanent = fail_after, permanent

    def send(self, text):
        if self.fail_after is not None and len(self.sent) >= self.fail_after:
            raise NotifyError("Telegram HTTP 500: boom", permanent=self.permanent)
        self.sent.append(text)

    def send_plain(self, text):
        self.send(text)


class FakeSource(Source):
    """Returns whatever the test queued; can raise SourceError (optionally with partial results)."""
    name = "linkedin"

    def __init__(self):
        super().__init__()
        self.queue: list = []
        self.plans: list[FetchPlan] = []

    @classmethod
    def parse(cls, records):
        return LinkedInApifySource.parse(records)

    def fetch(self, plan):
        self.plans.append(plan)
        nxt = self.queue.pop(0) if self.queue else []
        if isinstance(nxt, Exception):
            self.last_raw = list(getattr(nxt, "partial_raw", []))
            raise nxt
        self.last_raw = nxt
        self.last_runs = [{"query": "q", "items": len(nxt), "cost_usd": 0.001 * len(nxt)}]
        return self.parse(nxt)


class FakeIndeed(FakeSource):
    """Same as FakeSource, but named and parsed like the Indeed source."""
    name = "indeed"

    @classmethod
    def parse(cls, records):
        return IndeedJobSpySource.parse(records)


def make_services(settings, con, notifier=None, source=None, now=MON_NOON, apify=None):
    clock_box = {"now": now}
    svc = Services(settings=settings, con=con, source=source or FakeSource(), titles=TitleRules.from_settings(settings.search),
                   notifier=notifier, apify=apify, clock=lambda: clock_box["now"], sleep=lambda s: None)
    svc.clock_box = clock_box
    return svc


def job(jid, title="Chargé de Recrutement", company="Acme", location="Casablanca, Casablanca-Settat, Morocco"):
    return {"jobId": str(jid), "title": title, "company": company, "location": location, "datePosted": "2026-11-02",
            "url": f"https://ma.linkedin.com/jobs/view/{jid}"}


def indeed_job(n, title="Chargé de Recrutement", company="Acme", city="Casablanca", admin1="6"):
    """An Indeed record in the shape the adapter saves (allowlisted fields)."""
    return {"id": f"in-{n:016x}", "title": title, "company": company, "city": city, "admin1": admin1, "country": "MA",
            "date_posted": "2026-11-02", "job_url": f"https://ma.indeed.com/viewjob?jk={n:016x}"}
