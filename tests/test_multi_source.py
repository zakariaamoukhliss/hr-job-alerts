"""Two sources side by side: per-source config, ordering, seeding, fault isolation. Fake sources, no network."""
from datetime import timedelta

import pytest

from hr_job_alerts import cli
from hr_job_alerts.config import _merge
from hr_job_alerts.pipeline import poll
from hr_job_alerts.pipeline.poll import run_ticks, tick
from hr_job_alerts.sources.base import SourceError
from hr_job_alerts.storage import db
from tests.conftest import FakeIndeed, FakeNotifier, FakeSource, MON_NOON, indeed_job, job, make_services, utc


class StubApify:
    def __init__(self):
        self.calls = 0

    def month_usage_usd(self):
        self.calls += 1
        return 0.5


def pair(settings, con, notifier=None, now=MON_NOON):
    """LinkedIn and Indeed Services sharing one database and one notifier, as build_services makes them."""
    li = make_services(settings, con, notifier, FakeSource(), now=now, apify=StubApify())
    ind = make_services(settings, con, notifier, FakeIndeed(), now=now)
    ind.clock_box = li.clock_box                      # one clock for both
    ind.clock = li.clock
    return li, ind


def advance(svcs, minutes):
    svcs[0].clock_box["now"] += timedelta(minutes=minutes)


def alerts(n):
    return [m for m in n.sent if m.startswith("🆕")]


# ------------------------------------------------------------------------------------------------------------- config
def test_merge_lays_overrides_over_defaults_and_replaces_lists():
    base = {"a": 1, "fast": {"interval": 10, "window": 30}, "pages": [[60, 1]]}
    assert _merge(base, {"fast": {"window": 120}, "pages": [[180, 3]]}) == {"a": 1, "fast": {"interval": 10, "window": 120}, "pages": [[180, 3]]}
    assert _merge(base, None) == base and base["fast"]["window"] == 30, "the defaults are not modified"


def test_each_source_sees_its_own_schedule_and_queries(settings):
    li, ind = settings.schedule_for("linkedin"), settings.schedule_for("indeed")
    assert (li.fast.interval_minutes, li.fast.window_minutes, li.audit.window_hours) == (10, 30, 8)
    assert (ind.fast.interval_minutes, ind.fast.window_minutes, ind.audit.window_hours) == (10, 120, 24)
    assert ind.timezone == li.timezone and ind.active_hours.start == li.active_hours.start, "the rest is inherited"
    assert ind.seed.window_hours == 48 and li.seed.window_hours == 24
    assert [q.name for q in settings.queries_for("linkedin")] == ["hr_general", "recruiter", "hr_roles"]
    q = settings.queries_for("indeed")
    assert len(q) == 1 and q[0].name == "sweep" and q[0].keywords is None, "Indeed: one keyword-free sweep"
    assert settings.source_enabled("indeed") and settings.source_enabled("linkedin") and not settings.source_enabled("rekrute")


def test_the_seed_window_covers_the_widest_normal_window_so_no_old_posting_can_look_new(settings):
    """A posting older than the seed window could only be alerted later if a normal poll reaches back further than the seed did."""
    for src in ("linkedin", "indeed"):
        s = settings.schedule_for(src)
        assert s.seed.window_hours * 60 >= max(s.fast.max_window_minutes, s.audit.max_window_hours * 60), src


def test_the_page_ceiling_for_indeed_covers_a_full_day_of_postings(settings):
    """About 520 postings a day is 6 pages of 100. The ceiling must not cut a 24 h audit or a 48 h catch-up short."""
    from hr_job_alerts import schedule
    s = settings.schedule_for("indeed")
    assert schedule.pages_for(24 * 3600, s) >= 6 and schedule.pages_for(48 * 3600, s) >= 11
    assert schedule.pages_for(2 * 3600, s) >= 2 and s.seed.max_pages >= 11


# ------------------------------------------------------------------------------------------------------------- ticks
def test_indeed_is_introduced_silently_and_once_while_linkedin_keeps_its_hello(settings, con):
    n = FakeNotifier()
    li, ind = pair(settings, con, n)
    db.kv_set(con, "seeded:linkedin", "2026-11-04T09:31:00+00:00", MON_NOON)    # a deployment that already runs LinkedIn
    db.kv_set(con, "hello_sent", True, MON_NOON)
    ind.source.queue = [[indeed_job(1), indeed_job(2, "Assistante RH")], [], []]
    li.source.queue = [[], [], []]
    run_ticks([li, ind])
    assert alerts(n) == [], "the Indeed seed alerts nothing"
    assert db.kv_get(con, "seeded:indeed") and [r["notify_state"] for r in con.execute("SELECT notify_state FROM postings")] == ["seeded", "seeded"]
    intros = [m for m in n.sent if "Indeed is now polled too" in m]
    assert len(intros) == 1 and "Marked 2 postings" in intros[0]
    assert not any("is running" in m for m in n.sent), "LinkedIn's hello is not sent again"
    for _ in range(4):
        advance((li, ind), 5)
        run_ticks([li, ind])
    assert len([m for m in n.sent if "Indeed is now polled too" in m]) == 1


def test_a_fresh_install_seeds_both_sources_silently(settings, con):
    n = FakeNotifier()
    li, ind = pair(settings, con, n)
    li.source.queue = [[job(1)]]
    ind.source.queue = [[indeed_job(1)]]
    out = run_ticks([li, ind])
    assert out["linkedin"]["ran"] == "seed" and out["indeed"]["ran"] == "seed" and alerts(n) == []
    assert [m for m in n.sent if "is running" in m] and [m for m in n.sent if "Indeed is now polled too" in m]


def test_each_source_follows_its_own_schedule_and_alerts_with_its_own_source_name(settings, con):
    n = FakeNotifier()
    li, ind = pair(settings, con, n)
    li.source.queue = [[job(1)], [job(1), job(2, "Talent Acquisition Partner")]]
    ind.source.queue = [[indeed_job(1)], [indeed_job(1), indeed_job(2, "Responsable Recrutement")]]
    run_ticks([li, ind])                                       # both seed
    advance((li, ind), 10)
    out = run_ticks([li, ind])
    assert out["linkedin"]["ran"] == "fast" and out["indeed"]["ran"] == "fast"
    assert li.source.plans[-1].window_s == 1800 and ind.source.plans[-1].window_s == 7200
    assert li.source.plans[-1].pages == 1 and ind.source.plans[-1].pages == 3
    got = alerts(n)
    assert len(got) == 2 and got[0].startswith("🆕 <b>LinkedIn</b>") and got[1].startswith("🆕 <b>Indeed</b>"), "LinkedIn first"
    assert "jk=" in got[1]


def test_an_indeed_poll_never_touches_the_apify_budget(settings, con):
    li, ind = pair(settings, con, FakeNotifier())
    ind.source.queue = [[], []]
    tick(ind)                                                  # seed
    advance((li, ind), 15)
    tick(ind)
    assert db.kv_get(con, "budget:state") is None and li.apify.calls == 0, "Indeed has no spend limit and does not read Apify"
    li.source.queue = [[], []]
    tick(li)
    advance((li, ind), 15)
    out = tick(li)
    assert out["mode"] == "normal" and li.apify.calls == 1 and db.kv_get(con, "budget:state")["mode"] == "normal"


def test_a_source_that_crashes_cannot_stop_the_other_and_is_reported(settings, con, monkeypatch):
    n = FakeNotifier()
    li, ind = pair(settings, con, n)
    li.source.queue = [[job(1)]]
    real = poll.tick

    def flaky(svc):
        if svc.name == "indeed":
            raise RuntimeError("boom")
        return real(svc)
    monkeypatch.setattr(poll, "tick", flaky)
    out = run_ticks([li, ind])
    assert out["linkedin"]["ran"] == "seed" and "crashed" in out["indeed"] and "RuntimeError: boom" in out["indeed"]["crashed"]
    advance((li, ind), 5)
    run_ticks([li, ind])                                       # a second crash reaches the throttled failure alert
    assert any("Indeed polling is failing" in m for m in n.sent)
    assert len([m for m in n.sent if "Indeed polling is failing" in m]) == 1


def test_a_bug_inside_a_source_is_a_failed_poll_not_a_crashed_tick(settings, con):
    n = FakeNotifier()
    li, ind = pair(settings, con, n)

    class Buggy(FakeIndeed):
        def fetch(self, plan):
            raise KeyError("data")
    ind.source = Buggy()
    r = poll.run_poll(ind, "fast", 7200, 3)
    assert r.status == "failed" and "unexpected KeyError" in r.error
    assert db.last_run(con, "indeed")["status"] == "failed"


def test_a_failed_poll_never_reports_or_snapshots_the_previous_fetch(settings, con, tmp_path):
    """In serve mode one process lives for days: after a bug in fetch, last_raw must not still hold the last good rows."""
    li, ind = pair(settings, con, FakeNotifier())

    class OnceThenBug(FakeIndeed):
        def fetch(self, plan):
            if self.plans:
                raise KeyError("data")
            self.plans.append(plan)
            self.last_raw = [indeed_job(1), indeed_job(2, "Assistante RH")]
            return self.parse(self.last_raw)
    ind.source = OnceThenBug()
    assert poll.run_poll(ind, "fast", 7200, 3).items == 2
    bad = poll.run_poll(ind, "fast", 7200, 3)
    assert bad.status == "failed" and bad.items == 0 and bad.matched == 0
    assert db.last_run(con, "indeed")["items"] == 0


def test_a_failed_seed_is_retried_every_30_minutes_not_every_tick_and_alerts(settings, con):
    n = FakeNotifier()
    li, ind = pair(settings, con, n)
    ind.source.queue = [SourceError("Indeed: 1 problem(s): sweep: HTTP 403"), SourceError("Indeed: 1 problem(s): sweep: HTTP 403"), [indeed_job(1)]]
    assert tick(ind)["ran"] == "seed" and not db.kv_get(con, "seeded:indeed")
    assert n.sent == [], "one failure is not an alert yet"
    for _ in range(5):                                         # 5, 10, ... 25 minutes later: waiting
        advance((li, ind), 5)
        out = tick(ind)
        assert out["ran"] is None and out["waiting"].startswith("seed retry in")
    assert len(ind.source.plans) == 1, "a blocked source is not hammered every 5 minutes"
    advance((li, ind), 6)                                      # 31 minutes after the first failure
    assert tick(ind)["ran"] == "seed"
    assert any("Indeed polling is failing (2 polls in a row)" in m and "HTTP 403" in m for m in n.sent)
    advance((li, ind), 31)
    assert tick(ind)["ran"] == "seed" and db.kv_get(con, "seeded:indeed")
    assert any("Indeed polling is back" in m for m in n.sent), "and the recovery is announced"


def test_a_blocked_indeed_alerts_after_two_failed_polls_like_any_source(settings, con):
    n = FakeNotifier()
    li, ind = pair(settings, con, n)
    ind.source.queue = [[indeed_job(1)]] + [SourceError("Indeed: 1 problem(s): sweep: HTTP 429")] * 3
    tick(ind)                                                  # seed ok
    for _ in range(2):
        advance((li, ind), 10)
        assert tick(ind)["status"] == "failed"
    assert [m for m in n.sent if "Indeed polling is failing" in m and "HTTP 429" in m]


# ------------------------------------------------------------------------------------------------------------- cli
def test_build_services_makes_linkedin_first_and_only_linkedin_metered(settings, monkeypatch):
    for v, val in (("APIFY_TOKEN", "x"), ("TELEGRAM_BOT_TOKEN", None), ("TELEGRAM_CHAT_ID", None)):
        monkeypatch.delenv(v, raising=False) if val is None else monkeypatch.setenv(v, val)
    svcs = cli.build_services(settings)
    assert [s.name for s in svcs] == ["linkedin", "indeed"]
    assert svcs[0].apify is not None and svcs[1].apify is None
    assert svcs[0].con is svcs[1].con and svcs[0].titles is svcs[1].titles


def test_indeed_alone_needs_no_apify_token(settings, monkeypatch):
    monkeypatch.delenv("APIFY_TOKEN", raising=False)
    svcs = cli.build_services(settings, only=["indeed"])
    assert [s.name for s in svcs] == ["indeed"]
    with pytest.raises(cli.ConfigError, match="APIFY_TOKEN"):
        cli.build_services(settings, only=["linkedin"])


def test_a_disabled_source_is_not_built(tmp_path, monkeypatch):
    import shutil
    from pathlib import Path
    cfg = tmp_path / "config"
    shutil.copytree(Path(__file__).parent.parent / "config", cfg)
    (cfg / "sources.yaml").write_text((cfg / "sources.yaml").read_text().replace("indeed:\n  enabled: true", "indeed:\n  enabled: false"))
    monkeypatch.setenv("APIFY_TOKEN", "x")
    from hr_job_alerts.config import load_settings
    s = load_settings(cfg, tmp_path / "data")
    assert [x.name for x in cli.build_services(s)] == ["linkedin"]
    with pytest.raises(cli.ConfigError, match="indeed is not enabled"):
        cli.build_services(s, only=["indeed"])


def test_status_reports_each_source_separately(settings, con, capsys):
    li, ind = pair(settings, con, FakeNotifier())
    li.source.queue = [[job(1)]]
    ind.source.queue = [[indeed_job(1)]]
    run_ticks([li, ind])
    cli.cmd_status([li, ind])
    out = capsys.readouterr().out
    assert "\nlinkedin: seeded" in out and "\nindeed: seeded" in out and out.count("postings: 1 total") == 2


def test_seed_command_only_seeds_sources_that_are_not_seeded_yet(tmp_path, capsys, monkeypatch):
    from pathlib import Path
    monkeypatch.setenv("APIFY_TOKEN", "x")
    for v in ("TELEGRAM_BOT_TOKEN", "TELEGRAM_CHAT_ID"):
        monkeypatch.delenv(v, raising=False)
    seen = []

    def fake_seed(svc):
        seen.append(svc.name)
        return poll.PollResult(kind="seed", status="ok", items=3, matched=1)
    monkeypatch.setattr(cli, "run_seed", fake_seed)
    cfgdir = str(Path(__file__).parent.parent / "config")
    # LinkedIn already seeded in this data dir; Indeed is new
    from hr_job_alerts.config import load_settings
    con = db.connect(load_settings(cfgdir, tmp_path).db_path)
    db.kv_set(con, "seeded:linkedin", "2026-11-04T09:31:00+00:00", MON_NOON)
    con.close()
    assert cli.main(["--config-dir", cfgdir, "--data-dir", str(tmp_path), "seed"]) == 0
    assert seen == ["indeed"] and "indeed seed: ok" in capsys.readouterr().out
    assert cli.main(["--config-dir", cfgdir, "--data-dir", str(tmp_path), "seed", "--source", "linkedin"]) == 0
    assert seen == ["indeed", "linkedin"], "--source forces a re-seed"
