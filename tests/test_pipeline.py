import json
from datetime import timedelta

import pytest

from hr_job_alerts.pipeline.deliver import deliver_pending
from hr_job_alerts.pipeline.poll import run_poll, run_seed
from hr_job_alerts.sources.base import SourceError
from hr_job_alerts.storage import db
from tests.conftest import FakeNotifier, FakeSource, MON_NOON, job, make_services


def states(con):
    return dict(con.execute("SELECT source_job_id, notify_state FROM postings").fetchall())


def test_seed_is_silent_and_marks_everything_known(settings, con):
    n = FakeNotifier()
    svc = make_services(settings, con, n)
    svc.source.queue = [[job(1), job(2, "Talent Acquisition Partner")]]
    run_seed(svc)
    assert n.sent == [] and states(con) == {"li-1": "seeded", "li-2": "seeded"}
    assert db.kv_get(con, "seeded:linkedin") is not None


def test_a_job_is_alerted_exactly_once_across_polls_and_reruns(settings, con):
    n = FakeNotifier()
    svc = make_services(settings, con, n)
    svc.source.queue = [[job(1)], [job(1)], [job(1), job(2)], [job(1), job(2)]]
    for _ in range(4):                                  # overlapping windows return the same jobs again and again
        run_poll(svc, "fast", 1800, 1)
    assert len(n.sent) == 2 and states(con) == {"li-1": "sent", "li-2": "sent"}
    assert con.execute("SELECT COUNT(*) FROM postings").fetchone()[0] == 2


def test_seeded_jobs_are_never_alerted_when_they_show_up_again(settings, con):
    n = FakeNotifier()
    svc = make_services(settings, con, n)
    svc.source.queue = [[job(1)], [job(1), job(2)]]
    run_seed(svc)
    run_poll(svc, "fast", 1800, 1)
    assert len(n.sent) == 1 and "/jobs/view/2" in n.sent[0]


def test_filters_keep_only_hr_titles_in_morocco(settings, con, items):
    svc = make_services(settings, con, FakeNotifier())
    svc.source.queue = [items]
    r = run_poll(svc, "fast", 1800, 1)
    s = states(con)
    assert "li-9000000001" not in s, "a French location is dropped"
    assert "li-9000000002" not in s, "a public-sector 'Concours de Recrutement' notice is not an HR job"
    assert "li-9000000005" not in s and "li-None" not in s, "no url / no id: skipped by the parser"
    assert s["li-9000000003"] == "pending" or s["li-9000000003"] == "sent"
    assert "li-9000000004" in s, "a confidential employer (no company) is kept"
    assert r.dropped_country == 1 and r.dropped_title > 0 and r.matched == len(s)
    row = con.execute("SELECT * FROM postings WHERE source_job_id='li-9000000003'").fetchone()
    assert row["url"] == "https://ma.linkedin.com/jobs/view/charge-de-recrutement-9000000003" and row["city"] == "Casablanca"
    assert row["family"] == "core_recruiter" and json.loads(row["families"])[0] == "core_recruiter"


def test_no_description_or_personal_field_is_ever_stored(settings, con, items):
    svc = make_services(settings, con, FakeNotifier())
    svc.source.queue = [items]
    run_poll(svc, "fast", 1800, 1)
    cols = {r["name"] for r in con.execute("PRAGMA table_info(postings)")}
    assert not cols & {"description", "email", "emails", "phone", "recruiter", "logo"}


def test_a_failed_send_leaves_the_rest_pending_and_nothing_is_sent_twice(settings, con):
    n = FakeNotifier(fail_after=1)
    svc = make_services(settings, con, n)
    svc.source.queue = [[job(1), job(2), job(3)], []]
    r = run_poll(svc, "fast", 1800, 1)
    assert r.delivered.error and len(n.sent) == 1 and sorted(states(con).values()) == ["pending", "pending", "sent"]
    assert db.pending(con)[0]["notify_attempts"] == 1
    n.fail_after = None                                 # Telegram is back; the next tick retries
    d = deliver_pending(con, n, svc.titles, settings.notify.telegram, MON_NOON, lambda s: None)
    assert d.sent == 2 and len(n.sent) == 3 and set(states(con).values()) == {"sent"}
    assert len({m for m in n.sent}) == 3, "no duplicate message"


def test_without_telegram_postings_stay_pending(settings, con):
    svc = make_services(settings, con, None)
    svc.source.queue = [[job(1)]]
    r = run_poll(svc, "fast", 1800, 1)
    assert r.delivered.skipped == 1 and states(con) == {"li-1": "pending"}


def test_old_pending_alerts_expire_instead_of_flooding_on_recovery(settings, con):
    svc = make_services(settings, con, FakeNotifier())
    svc.source.queue = [[job(1)]]
    run_poll(svc, "fast", 1800, 1, silent=False, dry_run=False)
    con.execute("UPDATE postings SET notify_state='pending', first_seen='2026-11-01T20:00:00+00:00'")
    con.commit()
    d = deliver_pending(con, svc.notifier, svc.titles, settings.notify.telegram, MON_NOON, lambda s: None)
    assert d.expired == 1 and states(con) == {"li-1": "expired"}


def test_storm_guard_batches_a_burst(settings, con):
    n = FakeNotifier()
    svc = make_services(settings, con, n)
    svc.source.queue = [[job(i) for i in range(1, 26)]]
    r = run_poll(svc, "fast", 1800, 1)
    assert r.delivered.batched == 25 and r.delivered.sent == 0 and 1 <= len(n.sent) <= 3
    assert set(states(con).values()) == {"sent"}


def test_storm_guard_holds_an_absurd_burst_and_warns(settings, con):
    n = FakeNotifier()
    svc = make_services(settings, con, n)
    svc.source.queue = [[job(i) for i in range(1, 71)]]
    r = run_poll(svc, "fast", 1800, 1)
    assert r.delivered.held == 70 and len(n.sent) == 1 and "held" in n.sent[0] and set(states(con).values()) == {"held"}


def test_failures_alert_on_the_second_in_a_row_and_recovery_is_announced(settings, con):
    n = FakeNotifier()
    svc = make_services(settings, con, n)
    svc.source.queue = [SourceError("429"), SourceError("429"), [job(1)]]
    for _ in range(3):
        run_poll(svc, "fast", 1800, 1)
    assert [("failing" in m, "back after" in m) for m in n.sent[:2]] == [(True, False), (False, True)]
    assert db.last_run(con, "linkedin")["status"] == "ok"
    assert con.execute("SELECT COUNT(*) FROM runs WHERE status='failed'").fetchone()[0] == 2


def test_a_partial_failure_still_ingests_what_it_got(settings, con):
    from hr_job_alerts.sources.linkedin import LinkedInApifySource
    raw = [job(1)]
    err = SourceError("1 of 3 LinkedIn queries failed", partial=LinkedInApifySource.parse(raw), partial_raw=raw)
    svc = make_services(settings, con, FakeNotifier())
    svc.source.queue = [err]
    r = run_poll(svc, "fast", 1800, 1)
    assert r.status == "partial" and states(con) == {"li-1": "sent"}


def test_an_audit_marks_new_finds_as_late_catches_a_fast_poll_does_not(settings, con):
    svc = make_services(settings, con, FakeNotifier())
    svc.source.queue = [[job(1)], [job(1), job(2)]]
    run_poll(svc, "fast", 1800, 1)
    run_poll(svc, "audit", 28800, 2)
    late = dict(con.execute("SELECT source_job_id, late_catch FROM postings").fetchall())
    assert late == {"li-1": 0, "li-2": 1}


def test_dry_run_writes_nothing_and_sends_nothing(settings, con):
    n = FakeNotifier()
    svc = make_services(settings, con, n)
    svc.source.queue = [[job(1), job(2)]]
    r = run_poll(svc, "fast", 1800, 1, dry_run=True)
    assert r.new == 2 and len(r.new_titles) == 2 and n.sent == []
    assert con.execute("SELECT COUNT(*) FROM postings").fetchone()[0] == 0 and con.execute("SELECT COUNT(*) FROM runs").fetchone()[0] == 0


def test_each_run_writes_a_snapshot_with_allowlisted_records_only(settings, con, items):
    from hr_job_alerts import snapshots
    svc = make_services(settings, con, FakeNotifier())
    svc.source.queue = [items[:4]]
    r = run_poll(svc, "fast", 1800, 1)
    files = list(settings.snapshot_dir.rglob("*.json.gz"))
    assert len(files) == 1 and files[0].name == f"{r.run_id:06d}-fast.json.gz"
    snap = snapshots.load(files[0])
    assert snap["meta"]["window_s"] == 1800 and len(snap["records"]) == 4


def test_old_snapshots_are_pruned_after_14_days(settings):
    from datetime import datetime, timezone
    from hr_job_alerts import snapshots
    root = settings.snapshot_dir
    for day in ("2026-10-01", "2026-10-25", "2026-11-02"):
        snapshots.save(root, "linkedin", 1, "fast", datetime.fromisoformat(day + "T12:00:00+00:00"), [], {})
    assert snapshots.prune(root, MON_NOON, days=14) == 1
    assert sorted(p.name for p in (root / "linkedin").iterdir()) == ["2026-10-25", "2026-11-02"]
