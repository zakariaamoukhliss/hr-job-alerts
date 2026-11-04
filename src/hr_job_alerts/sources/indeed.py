"""Indeed Morocco through the pinned JobSpy 1.1.82 (its `jobspy.indeed.Indeed` scraper class, used directly).

Why the scraper class and not `scrape_jobs`:
- it lets us wrap the HTTP session and record the real status of every request. JobSpy swallows a non-OK status (it logs
  it at INFO and returns an empty page), so without this "blocked" and "quiet" look the same (CLAUDE.md principle 4);
- it gives the structured location (city, region number, country) instead of the printed "6, MA";
- no DataFrame, and none of `scrape_jobs`' non-daemon thread pool, so a hung request can never keep the process alive.

Privacy (principle 1): JobSpy parses the full description and derives `emails` from it. Both live in memory for a moment
and are dropped at once: `_allow()` reads an allowlist of attributes and nothing else.

The whole fetch runs in a daemon thread with a hard time limit, so a stuck Indeed call can never hold the lock that
LinkedIn polling needs.
"""
from __future__ import annotations

import logging
import math
import threading
import time
from dataclasses import dataclass, field

from ..models import RawPosting
from .base import FetchPlan, Query, Source, SourceError

log = logging.getLogger(__name__)

PAGE = 100  # rows per page, fixed inside JobSpy (`jobs_per_page`) and in its GraphQL query (`limit: 100`)
# Allowlist, not a denylist. This is the record the snapshot keeps and `parse` reads.
ALLOWED = ("id", "title", "company", "city", "admin1", "country", "date_posted", "job_url")
# A 401/403/429 stops Indeed for the rest of the run: no retry, no second query.
STOP_STATUSES = (401, 403, 429)
# Indeed's `admin1Code` for Morocco is the ISO 3166-2:MA region number. Checked against 691 real rows from the spike
# (1 Tanger, 2 Oujda and Nador, 3 Fès and Meknès, 4 Rabat and Kénitra, 5 Béni Mellal, 6 Casablanca, 7 Marrakech,
# 8 Errachidia, 9 Agadir, 10 Guelmim); 11 and 12 follow the same standard and were not seen.
REGIONS = {
    "1": "Tanger-Tétouan-Al Hoceïma", "2": "Oriental", "3": "Fès-Meknès", "4": "Rabat-Salé-Kénitra",
    "5": "Béni Mellal-Khénifra", "6": "Casablanca-Settat", "7": "Marrakech-Safi", "8": "Drâa-Tafilalet",
    "9": "Souss-Massa", "10": "Guelmim-Oued Noun", "11": "Laâyoune-Sakia El Hamra", "12": "Dakhla-Oued Ed-Dahab",
}


class _EmptyPage:
    """Stands in for the request JobSpy would send after the last page. See RecordingSession."""
    ok = True
    status_code = 200

    @staticmethod
    def json():
        return {"data": {"jobSearch": {"results": [], "pageInfo": {"nextCursor": None}}}}


class RecordingSession:
    """Wraps JobSpy's requests session.

    1. Records the HTTP status of every POST, so a block is visible (JobSpy hides it).
    2. Saves one request per query. JobSpy keeps paging until a page brings nothing new, so after the last page it
       repeats page 1 and gets only duplicates (measured in the spike: two identical requests for a 5-row window).
       When a response says `nextCursor` is null, the next request would be exactly that repeat, so it is answered
       locally with an empty page and never leaves the machine. Anything unexpected in the response means: do nothing
       special and let JobSpy behave as it normally does."""

    def __init__(self, inner):
        self._inner = inner
        self.statuses: list[int] = []
        self._last_page = False

    def post(self, *args, **kwargs):
        if self._last_page:
            self._last_page = False
            return _EmptyPage()
        r = self._inner.post(*args, **kwargs)
        self.statuses.append(r.status_code)
        try:
            self._last_page = bool(r.ok) and r.json()["data"]["jobSearch"]["pageInfo"]["nextCursor"] is None
        except Exception:  # noqa: BLE001 - any surprise: leave JobSpy's own behaviour alone
            self._last_page = False
        return r

    def __getattr__(self, name):
        return getattr(self._inner, name)


def _allow(job) -> dict:
    """The ONLY place that reads a JobSpy `JobPost`. Description, emails, salary and company details are never read."""
    loc = getattr(job, "location", None)
    country = getattr(loc, "country", None)
    if country is not None and not isinstance(country, str):  # a Country enum
        country = str(country.value[0])
    d = getattr(job, "date_posted", None)
    return {
        "id": job.id, "title": job.title, "company": getattr(job, "company_name", None),
        "city": getattr(loc, "city", None), "admin1": getattr(loc, "state", None), "country": country,
        "date_posted": d.isoformat() if hasattr(d, "isoformat") else (str(d) if d else None),
        "job_url": job.job_url,
    }


def _location(r: dict) -> str | None:
    """'Casablanca, Casablanca-Settat, Morocco'. Indeed's own printed form is 'Casablanca, 6, MA', or '6, MA' when the
    city is missing (which the location filter would read as a city called '6')."""
    parts = []
    city = (r.get("city") or "").strip()
    if city:
        parts.append(city)
    region = REGIONS.get(str(r.get("admin1") or "").strip())
    if region:
        parts.append(region)
    country = (r.get("country") or "").strip()
    if country:
        parts.append("Morocco" if country.upper() == "MA" else country)
    return ", ".join(parts) or None


def _jobspy_scraper():
    try:
        from jobspy.indeed import Indeed
    except ImportError:
        raise ImportError("python-jobspy is not installed (pip install '.[indeed]')") from None
    return Indeed()


@dataclass
class _Fetch:
    """One fetch's results. A worker that outlives its time limit keeps writing here, never into the next fetch."""
    results: list = field(default_factory=list)   # (Query, records, stats), appended one whole query at a time
    abandoned: bool = False


class IndeedJobSpySource(Source):
    name = "indeed"

    def __init__(self, cfg, *, scraper_factory=None, sleep=time.sleep):
        super().__init__()
        self.cfg = cfg
        self._factory = scraper_factory or _jobspy_scraper
        self._sleep = sleep

    # ------------------------------------------------------------------ pure part
    @classmethod
    def parse(cls, records: list[dict]) -> list[RawPosting]:
        out, seen = [], set()
        for r in records:
            jid, url, title = r.get("id"), r.get("job_url"), (r.get("title") or "").strip()
            if not jid or not url or not title:
                log.warning("indeed: skipping a record without id, url or title")
                continue
            if jid in seen:
                continue
            seen.add(jid)
            out.append(RawPosting(
                source=cls.name, source_job_id=str(jid), url=str(url), title=title,
                company=(r.get("company") or "").strip() or None, location=_location(r),
                posted_date=(r.get("date_posted") or "")[:10] or None, raw={k: r.get(k) for k in ALLOWED}))
        return out

    # ------------------------------------------------------------------ network part
    def _input(self, q: Query, plan: FetchPlan):
        from jobspy.model import Country, DescriptionFormat, ScraperInput, Site
        return ScraperInput(
            site_type=[Site.INDEED], country=Country.from_string(self.cfg.country), search_term=q.keywords or None,
            hours_old=max(1, math.ceil(plan.window_s / 3600)),  # Indeed's window is in whole hours
            results_wanted=max(1, plan.pages) * PAGE,
            description_format=DescriptionFormat.HTML)  # HTML skips a markdown conversion of text we throw away

    def _run_query(self, q: Query, plan: FetchPlan) -> tuple[list[dict], dict]:
        scraper = self._factory()
        rec = scraper.session = RecordingSession(scraper.session)
        t0 = time.monotonic()
        jobs = scraper.scrape(self._input(q, plan)).jobs
        records = [_allow(j) for j in jobs]  # from here on nothing but the allowlisted fields exists
        stats = {"query": q.name, "status": "ok", "items": len(records), "requests": len(rec.statuses),
                 "http": sorted(set(rec.statuses)), "secs": round(time.monotonic() - t0, 1), "cost_usd": 0.0}
        if len(records) >= max(1, plan.pages) * PAGE:  # the ceiling cut the answer: older rows in this window were not read
            stats["capped"] = True
            log.warning("indeed %s: page ceiling reached (%d rows); the window holds more", q.name, len(records))
        bad = [s for s in rec.statuses if not 200 <= s < 300]
        if bad:  # JobSpy returned what it had and logged the status; we make it a failure
            stats.update(status="error", error=f"HTTP {bad[0]}", blocked=bad[0] in STOP_STATUSES)
        return records, stats

    def _work(self, plan: FetchPlan, state: _Fetch) -> None:
        for i, q in enumerate(plan.queries):
            if state.abandoned:
                return
            if i:
                self._sleep(float(self.cfg.request_delay_seconds))
            try:
                records, stats = self._run_query(q, plan)
            except Exception as e:  # noqa: BLE001 - a changed payload or a dropped connection is a failed query, not a crash
                records, stats = [], {"query": q.name, "status": "error", "error": f"{type(e).__name__}: {str(e)[:150]}",
                                      "cost_usd": 0.0}
            state.results.append((q, records, stats))
            if stats.get("blocked"):
                log.warning("indeed: HTTP %s on '%s': stopping Indeed for this run", stats["error"], q.name)
                return

    def fetch(self, plan: FetchPlan) -> list[RawPosting]:
        state = _Fetch()
        t = threading.Thread(target=self._work, args=(plan, state), daemon=True, name="indeed-fetch")
        t.start()
        t.join(float(self.cfg.run_timeout_seconds))
        timed_out = t.is_alive()
        state.abandoned = True
        results = list(state.results)
        records: dict[str, dict] = {}
        errors: list[str] = []
        self.last_runs = []
        for q, recs, stats in results:
            self.last_runs.append(stats)
            if stats["status"] != "ok":
                errors.append(f"{q.name}: {stats.get('error')}")
            for r in recs:
                records.setdefault(str(r["id"]), r)
        done = {q.name for q, _, _ in results}
        skipped = [q.name for q in plan.queries if q.name not in done]
        if timed_out:
            errors.append(f"timed out after {self.cfg.run_timeout_seconds} s")
        elif skipped:
            errors.append("not run because Indeed was stopped: " + ", ".join(skipped))
        elif not errors and not records and getattr(self.cfg, "fail_on_empty", False) and not any(q.keywords for q in plan.queries):
            # Indeed Morocco lists about 520 postings a day (measured). A keyword-free search that returns nothing at all
            # is a block (JobSpy hides those behind an empty page) or an API change, never a quiet day.
            errors.append(f"no postings at all for a {max(1, math.ceil(plan.window_s / 3600))} h window, where Indeed normally "
                          "lists dozens: blocked, or the API changed")
        self.last_raw = list(records.values())
        postings = self.parse(self.last_raw)
        if errors:
            raise SourceError(f"Indeed: {len(errors)} problem(s): " + "; ".join(errors), partial=postings, partial_raw=self.last_raw)
        return postings
