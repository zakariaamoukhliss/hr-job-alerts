"""One poll: fetch -> filter (Morocco, HR title) -> snapshot -> idempotent ingest -> health -> deliver."""
from __future__ import annotations

import logging
import time
from dataclasses import dataclass, field
from datetime import datetime, timedelta
from typing import Callable

from .. import budget, schedule, snapshots
from ..config import Settings
from ..health import Health
from ..location import parse_location
from ..sources.apify import ApifyClient, ApifyError
from ..sources.base import FetchPlan, Query, Source, SourceError
from ..storage import db
from ..storage.db import PostingRow
from ..timeutil import iso, parse_iso, utcnow
from ..titles import TitleRules
from .deliver import DeliverResult, deliver_pending

log = logging.getLogger(__name__)


@dataclass
class Services:
    settings: Settings
    con: object
    source: Source
    titles: TitleRules
    notifier: object | None = None
    apify: ApifyClient | None = None
    clock: Callable[[], datetime] = utcnow
    sleep: Callable[[float], None] = time.sleep

    @property
    def name(self) -> str:
        return self.source.name


@dataclass
class PollResult:
    kind: str
    status: str
    run_id: int | None = None
    items: int = 0
    matched: int = 0
    new: int = 0
    dropped_country: int = 0
    dropped_title: int = 0
    error: str | None = None
    delivered: DeliverResult | None = None
    new_titles: list[str] = field(default_factory=list)


def select(postings, svc: Services) -> tuple[list[PostingRow], int, int]:
    """Keep Morocco + HR titles. A location with no country signal is kept: the query is scoped to Morocco."""
    c = svc.settings.search.country
    rows, no_country, no_title = [], 0, 0
    for p in postings:
        loc = parse_location(p.location, c.tokens, c.regions)
        if loc.country_ok is False:
            no_country += 1
            continue
        fams = svc.titles.classify(p.title)
        if not fams:
            no_title += 1
            continue
        rows.append(PostingRow(p.source, p.source_job_id, p.url, p.title, p.company, p.location, loc.city, p.posted_date, fams))
    return rows, no_country, no_title


def alert(svc: Services, message: str | None) -> None:
    """Failure and budget alerts use the same channel as job alerts. Best effort: a Telegram failure must not hide the
    poll's own result."""
    if not message:
        return
    log.warning("ALERT: %s", message)
    if svc.notifier is not None:
        try:
            svc.notifier.send_plain(message)
        except Exception as e:  # noqa: BLE001 - never let alerting crash a poll
            log.error("could not send the alert: %s", type(e).__name__)


def _plan(svc: Services, window_s: int, pages: int) -> FetchPlan:
    return FetchPlan([Query(q.name, q.keywords) for q in svc.settings.search.queries], window_s, pages)


def run_poll(svc: Services, kind: str, window_s: int, pages: int, *, silent: bool = False, dry_run: bool = False) -> PollResult:
    now = svc.clock()
    s = svc.settings
    res = PollResult(kind=kind, status="running")
    run_id = None if dry_run else db.start_run(svc.con, svc.name, kind, window_s, now)
    res.run_id = run_id
    health = Health(svc.con, svc.name, s.schedule.failure_alerts, now)
    error = None
    try:
        postings = svc.source.fetch(_plan(svc, window_s, pages))
    except SourceError as e:
        postings, error = e.partial, str(e)
    res.items = len(svc.source.last_raw)
    rows, res.dropped_country, res.dropped_title = select(postings, svc)
    res.matched = len(rows)
    res.status = "failed" if (error and not postings) else "partial" if error else "ok"
    res.error = error
    cost = round(sum(r.get("cost_usd", 0) or 0 for r in svc.source.last_runs), 4)

    if dry_run:
        known = {r["source_job_id"] for r in svc.con.execute("SELECT source_job_id FROM postings WHERE source=?", (svc.name,))}
        res.new = sum(1 for r in rows if r.source_job_id not in known)
        res.new_titles = [r.title for r in rows if r.source_job_id not in known]
        return res

    try:
        snapshots.save(s.snapshot_dir, svc.name, run_id, kind, now, svc.source.last_raw,
                       {"window_s": window_s, "pages": pages, "status": res.status, "runs": svc.source.last_runs})
    except OSError as e:
        log.error("snapshot not saved: %s", e)
    new_ids = db.upsert_postings(svc.con, run_id, kind, rows, silent=silent, now=now)
    res.new = len(new_ids)
    db.finish_run(svc.con, run_id, svc.clock(), status=res.status, items=res.items, matched=res.matched, new_count=res.new,
                  cost_usd=cost, error=error)

    if not silent:  # a seed run is silent in every respect, including health
        alert(svc, health.failure(error) if error else health.success())
        if kind == "audit" and res.status == "ok":
            alert(svc, health.audit_items(res.items))
        res.delivered = deliver_pending(svc.con, svc.notifier, svc.titles, s.notify.telegram, svc.clock(), svc.sleep)
    log.info("%s %s: status=%s items=%d matched=%d new=%d window=%ds cost~$%.3f", svc.name, kind, res.status, res.items,
             res.matched, res.new, window_s, cost)
    return res


def run_seed(svc: Services) -> PollResult:
    """Silent first run: everything currently listed is marked as already known, so day one does not flood the phone."""
    cfg = svc.settings.schedule.seed
    res = run_poll(svc, "seed", int(cfg.window_hours * 3600), int(cfg.max_pages), silent=True)
    if res.status == "ok":
        db.kv_set(svc.con, f"seeded:{svc.name}", iso(svc.clock()), svc.clock())
    return res


# ---------------------------------------------------------------------------------------------- tick
def budget_mode(svc: Services, now: datetime) -> str:
    """Month-to-date Apify spend decides normal / slow / stop. Checked at most every 15 minutes."""
    cfg = svc.settings.schedule.budget
    st = db.kv_get(svc.con, "budget:state", {})
    if st and (now - parse_iso(st["checked_at"])).total_seconds() < 900:
        return st["mode"]
    spend = None
    try:
        spend = svc.apify.month_usage_usd() if svc.apify else None
    except ApifyError as e:
        log.warning("could not read Apify usage (%s); keeping mode %s", e.kind, st.get("mode", "normal"))
    mode = budget.decide(spend, cfg) if spend is not None else st.get("mode", "normal")
    day, token = now.strftime("%Y-%m-%d"), None
    if mode != "normal" and st.get("alerted") != f"{day}:{mode}":
        token = f"{day}:{mode}"
        if mode == "slow":
            alert(svc, f"💸 Apify spend is ${spend:.2f} this month (stop at ${cfg.stop_at_usd:.2f}). LinkedIn polling slowed to every {cfg.slow_interval_minutes} minutes.")
        else:
            alert(svc, f"🛑 Apify spend is ${spend:.2f} this month, at the ${cfg.stop_at_usd:.2f} limit. LinkedIn polling is stopped until the budget resets or is raised.")
    db.kv_set(svc.con, "budget:state", {"mode": mode, "spend": spend, "checked_at": iso(now), "alerted": token or st.get("alerted")}, now)
    return mode


def hello(svc: Services, seed: PollResult | None) -> None:
    """One message the first time Telegram works after the seed: proof the whole chain is alive. Retried until it lands."""
    if svc.notifier is None or db.kv_get(svc.con, "hello_sent") or not db.kv_get(svc.con, f"seeded:{svc.name}"):
        return
    try:
        svc.notifier.send_plain("✅ hr-job-alerts is running. New HR postings in Morocco will appear here as they are found "
                                f"(LinkedIn first). {('Marked ' + str(seed.matched) + ' postings already listed as known, so you are not flooded. ') if seed else ''}"
                                "Mute this chat if it gets busy.")
        db.kv_set(svc.con, "hello_sent", True, svc.clock())
    except Exception as e:  # noqa: BLE001 - alerting must never break the tick; it is retried on the next one
        log.error("could not send the hello message: %s", e)


def tick(svc: Services) -> dict:
    """What cron runs every 5 minutes. Decides, runs at most one poll, then retries any pending deliveries."""
    now, s = svc.clock(), svc.settings
    out: dict = {"ran": None}
    if not db.kv_get(svc.con, f"seeded:{svc.name}"):
        r = run_seed(svc)
        out.update(ran="seed", status=r.status, items=r.items, matched=r.matched)
        hello(svc, r)
        return out
    hello(svc, None)
    mode = budget_mode(svc, now) if schedule.is_active(now, s.schedule) else "normal"
    out["mode"] = mode

    def started(**kw):
        r = db.last_run(svc.con, svc.name, **kw)
        return parse_iso(r["started"]) if r else None

    task = schedule.due_task(now, s.schedule, last_start_any=started(), last_start_audit=started(kinds=("audit", "seed")),  # the seed covered the same ground as an audit
                             last_ok_start=started(statuses=("ok",)), mode=mode)
    if task:
        r = run_poll(svc, task.kind, task.window_s, task.pages)
        out.update(ran=task.kind, status=r.status, items=r.items, matched=r.matched, new=r.new)
    else:
        d = deliver_pending(svc.con, svc.notifier, svc.titles, s.notify.telegram, now, svc.sleep)
        out["delivered"] = d.sent + d.batched
    today = now.strftime("%Y-%m-%d")
    if db.kv_get(svc.con, "pruned_on") != today:
        snapshots.prune(s.snapshot_dir, now, days=14)
        db.kv_set(svc.con, "pruned_on", today, now)
    return out
