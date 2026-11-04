"""What is due. Railway cron ticks every 5 minutes in UTC and is only approximate; the app decides, in Casablanca time."""
from __future__ import annotations

import math
import zoneinfo
from dataclasses import dataclass
from datetime import datetime, time
from zoneinfo import ZoneInfo

# Ignore the container's system time-zone database, which can be years stale (Morocco's UTC offset changed in 2026):
# the pinned `tzdata` package is the single source of truth. Never hard-code an offset.
zoneinfo.reset_tzpath(to=[])

_DAYS = ["mon", "tue", "wed", "thu", "fri", "sat", "sun"]
SLACK_S = 90  # ticks jitter by a few minutes; a poll that is 90 s early is still on time


@dataclass
class Task:
    kind: str       # fast | audit
    window_s: int
    pages: int


def _hm(s: str) -> time:
    h, m = s.split(":")
    return time(int(h), int(m))


def is_active(now: datetime, cfg) -> bool:
    local = now.astimezone(ZoneInfo(cfg.timezone))
    if _DAYS[local.weekday()] not in [d.lower() for d in cfg.active_days]:
        return False
    return _hm(cfg.active_hours.start) <= local.time() < _hm(cfg.active_hours.end)


def pages_for(window_s: int, cfg) -> int:
    for minutes, pages in cfg.pages_by_window_minutes:
        if window_s <= minutes * 60:
            return int(pages)
    return int(cfg.pages_by_window_minutes[-1][1])


def interval_s(kind: str, cfg, mode: str = "normal") -> int:
    if kind == "audit":
        return int(cfg.audit.interval_hours * 3600)
    if mode == "slow":
        return int(cfg.budget.slow_interval_minutes * 60)
    return int(cfg.fast.interval_minutes * 60)


def window_for(kind: str, now: datetime, last_ok_start: datetime | None, cfg, mode: str = "normal") -> int:
    """Base window, widened after a gap so that nothing posted while we were not looking is lost.
    After any gap the window covers (time since the last good poll) plus the same lag allowance as normal polling
    (base window minus interval), capped. A normal tick therefore uses exactly the base window."""
    if kind == "audit":
        base, cap = int(cfg.audit.window_hours * 3600), int(cfg.audit.max_window_hours * 3600)
    else:
        base, cap = int(cfg.fast.window_minutes * 60), int(cfg.fast.max_window_minutes * 60)
    allowance = max(base - interval_s(kind, cfg, "normal"), 300)
    if last_ok_start is None:
        return min(base, cap)
    since = max(0, int((now - last_ok_start).total_seconds()))
    return min(max(base, since + allowance), cap)


def due_task(now: datetime, cfg, *, last_start_any: datetime | None, last_start_audit: datetime | None,
             last_ok_start: datetime | None, mode: str = "normal") -> Task | None:
    """At most one poll per tick: the audit if it is due (it covers everything), else the fast poll."""
    if mode == "stop" or not is_active(now, cfg):
        return None

    def elapsed(t):
        return math.inf if t is None else (now - t).total_seconds()

    if elapsed(last_start_audit) >= interval_s("audit", cfg) - SLACK_S:
        kind = "audit"
    elif elapsed(last_start_any) >= interval_s("fast", cfg, mode) - SLACK_S:
        kind = "fast"
    else:
        return None
    w = window_for(kind, now, last_ok_start, cfg, mode)
    return Task(kind, w, pages_for(w, cfg))
