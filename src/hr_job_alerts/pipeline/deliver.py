"""Send pending postings. Send first, then mark: a crash between the two can repeat one alert, which is accepted
(a lost alert costs the job, a rare duplicate costs a glance). A failed send leaves the row pending for the next tick."""
from __future__ import annotations

import logging
import time
from dataclasses import dataclass
from datetime import datetime, timedelta

from ..notify.telegram import NotifyError, format_batch, format_posting
from ..storage import db
from ..timeutil import parse_iso

log = logging.getLogger(__name__)


@dataclass
class DeliverResult:
    sent: int = 0
    batched: int = 0
    held: int = 0
    expired: int = 0
    skipped: int = 0   # no notifier configured
    error: str | None = None


def deliver_pending(con, notifier, titles, cfg, now: datetime, sleep=time.sleep) -> DeliverResult:
    res = DeliverResult()
    rows = db.pending(con)
    # Alerts that waited too long (an outage) are dropped quietly instead of flooding the chat on recovery.
    cutoff = now - timedelta(hours=float(cfg.max_pending_age_hours))
    stale = [r["id"] for r in rows if parse_iso(r["first_seen"]) < cutoff]
    db.set_state(con, stale, "expired")
    res.expired = len(stale)
    rows = [r for r in rows if r["id"] not in set(stale)]
    if not rows:
        return res
    if notifier is None:
        res.skipped = len(rows)
        log.warning("Telegram is not configured: %d postings stay pending", len(rows))
        return res
    try:
        if len(rows) > int(cfg.hold_above):
            db.set_state(con, [r["id"] for r in rows], "held")
            res.held = len(rows)
            notifier.send_plain(f"⚠️ {len(rows)} new postings appeared at once. That is far more than normal (a parser or ID "
                                "change is likely), so they are held and not sent. Run `hr-job-alerts release-held` to send them.")
        elif len(rows) > int(cfg.batch_above):
            i = 0
            for msg, n in format_batch(rows, titles.labels):
                notifier.send(msg)
                db.set_state(con, [r["id"] for r in rows[i:i + n]], "sent", now)
                res.batched += n
                i += n
                sleep(float(cfg.send_interval_seconds))
        else:
            for r in rows:
                notifier.send(format_posting(r, titles.label(r["family"])))
                db.mark_sent(con, r["id"], now)
                res.sent += 1
                sleep(float(cfg.send_interval_seconds))
    except NotifyError as e:
        res.error = str(e)
        log.error("Telegram delivery stopped: %s", e)
        for r in db.pending(con):  # re-read: rows already sent in this cycle are no longer pending
            db.bump_attempts(con, r["id"])
    return res
