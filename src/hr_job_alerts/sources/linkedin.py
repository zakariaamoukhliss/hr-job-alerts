"""LinkedIn through a hosted Apify actor (its residential proxies get through where datacenter IPs are refused)."""
from __future__ import annotations

import logging
import math
from concurrent.futures import ThreadPoolExecutor

from ..models import RawPosting
from .apify import ApifyClient, ApifyError
from .base import FetchPlan, Query, Source, SourceError

log = logging.getLogger(__name__)

# Allowlist, not a denylist (CLAUDE.md principle 1). The actor also returns logo/source/extractedAt: dropped.
ALLOWED = ("jobId", "title", "company", "location", "datePosted", "url")
# The actor's own time menu; the real window is set through linkedinParams f_TPR, which overrides it.
_TIME_MENU = (3600, 21600, 43200, 86400, 604800, 2592000)


def _menu(window_s: int) -> str:
    return f"r{next((m for m in _TIME_MENU if m >= window_s), _TIME_MENU[-1])}"


class LinkedInApifySource(Source):
    name = "linkedin"

    def __init__(self, cfg, apify: ApifyClient, price_per_job_usd: float = 0.001, max_workers: int = 3):
        super().__init__()
        self.cfg, self.apify, self.price, self.max_workers = cfg, apify, price_per_job_usd, max_workers

    # ------------------------------------------------------------------ pure part
    @classmethod
    def parse(cls, records: list[dict]) -> list[RawPosting]:
        out, seen = [], set()
        for r in records:
            jid, url, title = r.get("jobId"), r.get("url"), (r.get("title") or "").strip()
            if not jid or not url or not title:
                log.warning("linkedin: skipping a record without id, url or title")
                continue
            if jid in seen:
                continue
            seen.add(jid)
            posted = (r.get("datePosted") or "")[:10] or None
            out.append(RawPosting(
                source=cls.name, source_job_id=f"li-{jid}", url=str(url).split("?")[0], title=title,
                company=(r.get("company") or "").strip() or None, location=(r.get("location") or "").strip() or None,
                posted_date=posted, raw={k: r.get(k) for k in ALLOWED}))
        return out

    # ------------------------------------------------------------------ network part
    def _input(self, q: Query, window_s: int, pages: int) -> dict:
        body = {
            "location": self.cfg.location, "timePosted": _menu(window_s), "sortBy": "DD",  # newest first
            "maxPages": pages, "fetchDescription": bool(self.cfg.fetch_description),
            "maxRequestsPerCrawl": pages * 3 + 2,
            "linkedinParams": {"f_TPR": f"r{int(window_s)}"},  # the real window (override verified in S13)
            "proxy": {"useApifyProxy": True, "apifyProxyGroups": list(self.cfg.proxy_groups)},
        }
        if q.keywords:
            body["keywords"] = q.keywords
        return body

    def _run_query(self, q: Query, window_s: int, pages: int) -> tuple[Query, list[dict], dict]:
        cap = pages * 10 * self.price * float(self.cfg.max_charge_multiplier)
        res = self.apify.run_actor(self.cfg.actor, self._input(q, window_s, pages), max_charge_usd=cap,
                                   timeout_s=int(self.cfg.run_timeout_seconds), poll_s=float(self.cfg.status_poll_seconds))
        stats = {"query": q.name, "run_id": res.run_id, "status": res.status, "items": len(res.items), "pages": pages,
                 "cost_usd": round(len(res.items) * self.price, 4)}
        if len(res.items) >= pages * 10 and pages < 12:  # every page came back full: there may be more
            log.warning("linkedin %s: page cap reached (%d items), fetching again with more pages", q.name, len(res.items))
            res2 = self.apify.run_actor(self.cfg.actor, self._input(q, window_s, pages * 2), max_charge_usd=cap * 2,
                                        timeout_s=int(self.cfg.run_timeout_seconds), poll_s=float(self.cfg.status_poll_seconds))
            stats.update(items=len(res2.items), pages=pages * 2, run_id=res2.run_id, rerun=True,
                         cost_usd=round((len(res.items) + len(res2.items)) * self.price, 4))
            return q, res2.items, stats
        return q, res.items, stats

    def fetch(self, plan: FetchPlan) -> list[RawPosting]:
        records: dict[str, dict] = {}
        errors: list[tuple[str, str]] = []
        self.last_runs = []

        def one(q):
            try:
                return self._run_query(q, plan.window_s, plan.pages)
            except ApifyError as e:
                return q, e, None

        with ThreadPoolExecutor(max_workers=max(1, min(self.max_workers, len(plan.queries)))) as ex:
            results = list(ex.map(one, plan.queries))
        for q, items, stats in results:
            if isinstance(items, ApifyError):
                errors.append((q.name, str(items)))
                self.last_runs.append({"query": q.name, "error": str(items), "kind": items.kind})
                continue
            self.last_runs.append(stats)
            for it in items:
                jid = it.get("jobId")
                if jid:
                    records.setdefault(str(jid), {k: it.get(k) for k in ALLOWED})
        self.last_raw = list(records.values())
        postings = self.parse(self.last_raw)
        if errors:
            kinds = ", ".join(sorted({r.get("kind", "?") for r in self.last_runs if "error" in r}))
            grouped: dict[str, list[str]] = {}
            for name, text in errors:
                grouped.setdefault(text, []).append(name)  # identical failures (a dead token fails all queries) are said once
            everything_failed_alike = len(grouped) == 1 and len(errors) == len(plan.queries)
            detail = "; ".join(text if everything_failed_alike else f"{', '.join(names)}: {text}" for text, names in grouped.items())
            raise SourceError(f"{len(errors)} of {len(plan.queries)} LinkedIn queries failed ({kinds}): {detail}",
                              partial=postings, partial_raw=self.last_raw)
        return postings
