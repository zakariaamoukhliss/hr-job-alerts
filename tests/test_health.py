from datetime import timedelta

from hr_job_alerts.health import Health
from tests.conftest import MON_NOON


def h(con, settings, now=MON_NOON):
    return Health(con, "linkedin", settings.schedule.failure_alerts, now)


def test_alert_only_after_consecutive_failures_then_throttled_then_repeats(con, settings):
    assert h(con, settings).failure("boom") is None                         # one blip is not an alert
    assert "failing (2 polls in a row)" in h(con, settings).failure("boom")  # second one is
    assert h(con, settings, MON_NOON + timedelta(minutes=10)).failure("boom") is None   # throttled
    assert h(con, settings, MON_NOON + timedelta(hours=13)).failure("boom") is not None  # repeats after 12 h


def test_recovery_message_only_if_an_alert_was_sent(con, settings):
    h(con, settings).failure("x")
    assert h(con, settings).success() is None                               # recovered before any alert: silent
    h(con, settings).failure("x")
    h(con, settings).failure("x")
    assert "back after 2 failed polls" in h(con, settings).success()
    assert h(con, settings).success() is None                               # and only once


def test_silent_empty_audits_alert_then_recover(con, settings):
    assert h(con, settings).audit_items(0) is None
    msg = h(con, settings).audit_items(0)
    assert msg and "no postings at all in 2 audit sweeps" in msg
    assert h(con, settings).audit_items(0) is None                          # throttled
    assert "returning postings again" in h(con, settings).audit_items(12)
    assert h(con, settings).audit_items(12) is None
