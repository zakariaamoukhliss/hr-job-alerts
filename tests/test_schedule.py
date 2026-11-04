import zoneinfo
from datetime import datetime, timedelta, timezone
from zoneinfo import ZoneInfo

from hr_job_alerts import schedule
from tests.conftest import MON_NOON, utc


def at_local(y, mo, d, h, m, cfg):
    """A UTC moment built from a Casablanca wall-clock time: independent of what the offset happens to be."""
    return datetime(y, mo, d, h, m, tzinfo=ZoneInfo(cfg.timezone)).astimezone(timezone.utc)


def test_active_hours_are_wall_clock_time_in_casablanca(settings):
    c = settings.schedule
    assert schedule.is_active(at_local(2026, 11, 2, 7, 0, c), c)        # Monday 07:00 local: first active minute
    assert not schedule.is_active(at_local(2026, 11, 2, 6, 59, c), c)
    assert schedule.is_active(at_local(2026, 11, 2, 21, 59, c), c)
    assert not schedule.is_active(at_local(2026, 11, 2, 22, 0, c), c)
    assert not schedule.is_active(at_local(2026, 11, 1, 12, 0, c), c)   # Sunday: not an active day
    assert schedule.is_active(at_local(2026, 11, 7, 12, 0, c), c)       # Saturday: active


def test_offset_comes_from_tzdata_not_a_constant(settings):
    """tzdata 2026e/2026f: Morocco was UTC+1 (UTC+0 in Ramadan) until 2026-09-20 02:00, then UTC+0 permanently.
    The same UTC instant is therefore a different wall-clock time before and after the change. If a future tzdata
    changes Morocco again, this documents it: update the expectation together with docs/decisions.md."""
    tz = ZoneInfo(settings.schedule.timezone)
    assert utc(2026, 6, 15, 6, 30).astimezone(tz).utcoffset() == timedelta(hours=1)
    assert utc(2026, 11, 2, 6, 30).astimezone(tz).utcoffset() == timedelta(hours=0)
    assert schedule.is_active(utc(2026, 6, 15, 6, 30), settings.schedule)       # 07:30 local in June
    assert not schedule.is_active(utc(2026, 11, 2, 6, 30), settings.schedule)   # 06:30 local in November


def test_system_tz_database_is_ignored():
    assert zoneinfo.TZPATH == ()   # only the pinned `tzdata` package is used


def test_pages_grow_with_window(settings):
    c = settings.schedule
    assert [schedule.pages_for(m * 60, c) for m in (30, 60, 61, 240, 600, 1440, 5000)] == [1, 1, 2, 2, 4, 6, 6]


def test_normal_tick_uses_exactly_the_base_window(settings):
    c = settings.schedule
    assert schedule.window_for("fast", MON_NOON, MON_NOON - timedelta(minutes=10), c) == 30 * 60
    assert schedule.window_for("audit", MON_NOON, MON_NOON - timedelta(hours=6), c) == 8 * 3600


def test_window_widens_after_a_gap_and_is_capped(settings):
    c = settings.schedule
    assert schedule.window_for("fast", MON_NOON, MON_NOON - timedelta(hours=9), c) == 9 * 3600 + 20 * 60   # since + (30-10) min allowance
    assert schedule.window_for("fast", MON_NOON, MON_NOON - timedelta(days=5), c) == 24 * 3600              # capped
    assert schedule.window_for("fast", MON_NOON, None, c) == 30 * 60                                        # first ever poll


def test_due_logic_at_most_one_poll_and_audit_first(settings):
    c, now = settings.schedule, MON_NOON
    kw = dict(last_ok_start=now - timedelta(minutes=10))
    t = schedule.due_task(now, c, last_start_any=now - timedelta(minutes=10), last_start_audit=now - timedelta(hours=7), **kw)
    assert t.kind == "audit"                                                    # audit due: it covers everything
    t = schedule.due_task(now, c, last_start_any=now - timedelta(minutes=10), last_start_audit=now - timedelta(hours=1), **kw)
    assert t.kind == "fast" and t.window_s == 30 * 60 and t.pages == 1
    # 5-minute cron tick: 5 minutes after the last poll is too early; the tick after that is on time
    assert schedule.due_task(now, c, last_start_any=now - timedelta(minutes=5), last_start_audit=now - timedelta(hours=1), **kw) is None
    # cron jitter: 9 minutes after the last poll is within the 90 s slack
    assert schedule.due_task(now, c, last_start_any=now - timedelta(minutes=9), last_start_audit=now - timedelta(hours=1), **kw)


def test_budget_modes_change_or_stop_polling(settings):
    c, now = settings.schedule, MON_NOON
    last = dict(last_start_audit=now - timedelta(hours=1), last_ok_start=now - timedelta(minutes=15))
    assert schedule.due_task(now, c, last_start_any=now - timedelta(minutes=15), mode="slow", **last) is None   # slow: every 30 min
    assert schedule.due_task(now, c, last_start_any=now - timedelta(minutes=31), mode="slow", **last).kind == "fast"
    assert schedule.due_task(now, c, last_start_any=None, last_start_audit=None, last_ok_start=None, mode="stop") is None


def test_nothing_is_due_outside_active_hours(settings):
    night = utc(2026, 11, 2, 23, 0)
    assert schedule.due_task(night, settings.schedule, last_start_any=None, last_start_audit=None, last_ok_start=None) is None
