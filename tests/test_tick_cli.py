from datetime import timedelta

import pytest

from hr_job_alerts import cli
from hr_job_alerts.lock import Locked, file_lock
from hr_job_alerts.pipeline.poll import tick
from hr_job_alerts.sources.apify import ApifyError
from hr_job_alerts.storage import db
from tests.conftest import FakeNotifier, MON_NOON, job, make_services, utc


class StubApify:
    def __init__(self, spend=0.5, fail=False):
        self.spend, self.fail, self.calls = spend, fail, 0

    def month_usage_usd(self):
        self.calls += 1
        if self.fail:
            raise ApifyError("boom", "server")
        return self.spend


def advance(svc, minutes):
    svc.clock_box["now"] = svc.clock_box["now"] + timedelta(minutes=minutes)


def test_first_tick_seeds_silently_then_the_schedule_takes_over(settings, con):
    n, a = FakeNotifier(), StubApify()
    svc = make_services(settings, con, n, apify=a)
    svc.source.queue = [[job(1)], [job(1), job(2)], [job(2), job(3)]]
    alerts = lambda: [m for m in n.sent if "is running" not in m]       # the one-time hello is not a job alert
    assert tick(svc)["ran"] == "seed" and alerts() == [] and len(n.sent) == 1, "seeding sends no job alert, only the hello"
    advance(svc, 5)
    assert tick(svc)["ran"] is None, "5 minutes after the seed nothing is due (and the seed counts as the first audit)"
    advance(svc, 5)
    out = tick(svc)
    assert out["ran"] == "fast" and out["new"] == 1 and len(alerts()) == 1 and "/jobs/view/2" in alerts()[0]
    assert svc.source.plans[-1].window_s == 1800 and svc.source.plans[-1].pages == 1
    advance(svc, 5)
    assert tick(svc)["ran"] is None
    advance(svc, 5)
    assert tick(svc)["ran"] == "fast"
    assert len(alerts()) == 2 and "/jobs/view/3" in alerts()[1]


def test_nothing_runs_outside_active_hours_and_the_morning_window_covers_the_night(settings, con):
    svc = make_services(settings, con, FakeNotifier(), apify=StubApify(), now=utc(2026, 11, 2, 21, 0))
    svc.source.queue = [[job(1)], [], []]
    tick(svc)                                                         # seeds at 21:00 local
    svc.clock_box["now"] = utc(2026, 11, 2, 23, 30)
    assert tick(svc)["ran"] is None                                   # night: nothing
    svc.clock_box["now"] = utc(2026, 11, 3, 7, 0)
    out = tick(svc)
    assert out["ran"] == "audit"                                      # first tick of the day: the audit, 10 h after the seed
    assert svc.source.plans[-1].window_s == 10 * 3600 + 2 * 3600      # gap since last good poll + the audit's 2 h lag allowance
    assert svc.source.plans[-1].pages == 4


def test_budget_slow_and_stop_modes(settings, con):
    n, a = FakeNotifier(), StubApify(spend=4.2)
    svc = make_services(settings, con, n, apify=a)
    svc.source.queue = [[], [], [], []]
    tick(svc)                                                         # seed
    advance(svc, 20)
    assert tick(svc)["mode"] == "slow" and any("slowed to every 30 minutes" in m for m in n.sent)
    a.spend = 4.7
    advance(svc, 20)                                                  # budget state is cached for 15 minutes
    out = tick(svc)
    assert out["mode"] == "stop" and out["ran"] is None and any("stopped" in m for m in n.sent)
    sent = len(n.sent)
    advance(svc, 20)
    assert tick(svc)["ran"] is None and len(n.sent) == sent, "the stop alert is sent once, not on every tick"


def test_a_failing_usage_call_never_stops_polling(settings, con):
    svc = make_services(settings, con, FakeNotifier(), apify=StubApify(fail=True))
    svc.source.queue = [[], []]
    tick(svc)
    advance(svc, 20)
    assert tick(svc)["mode"] == "normal"


def test_budget_is_checked_at_most_every_15_minutes(settings, con):
    a = StubApify()
    svc = make_services(settings, con, FakeNotifier(), apify=a)
    svc.source.queue = [[]] * 5
    tick(svc)
    for _ in range(3):
        advance(svc, 5)
        tick(svc)
    assert a.calls == 1


def test_only_one_run_at_a_time(tmp_path):
    p = tmp_path / ".lock"
    with file_lock(p):
        with pytest.raises(Locked):
            with file_lock(p):
                pass
    with file_lock(p):                                                # released when the first holder is done
        pass


def test_cli_status_works_on_an_empty_database(tmp_path, capsys, monkeypatch):
    for v in ("APIFY_TOKEN", "TELEGRAM_BOT_TOKEN", "TELEGRAM_CHAT_ID"):
        monkeypatch.delenv(v, raising=False)
    rc = cli.main(["--config-dir", str(cli.__file__ and (__import__("pathlib").Path(__file__).parent.parent / "config")),
                   "--data-dir", str(tmp_path), "status"])
    out = capsys.readouterr().out
    assert rc == 0 and "hr-job-alerts status" in out and "NOT configured" in out and "tzdata" in out


def test_cli_tick_without_a_token_fails_clearly_and_leaks_nothing(tmp_path, capsys, monkeypatch):
    monkeypatch.delenv("APIFY_TOKEN", raising=False)
    rc = cli.main(["--config-dir", str(__import__("pathlib").Path(__file__).parent.parent / "config"), "--data-dir", str(tmp_path), "tick"])
    assert rc == 1 and "APIFY_TOKEN is not set" in capsys.readouterr().err


def test_hello_is_sent_once_after_the_seed_and_retried_until_it_lands(settings, con):
    n = FakeNotifier(fail_after=0)                                     # Telegram not reachable yet
    svc = make_services(settings, con, n, apify=StubApify())
    svc.source.queue = [[job(1)], []]
    tick(svc)
    assert n.sent == [] and db.kv_get(con, "hello_sent") is None
    n.fail_after = None
    advance(svc, 5)
    tick(svc)
    advance(svc, 5)
    tick(svc)
    hellos = [m for m in n.sent if "is running" in m]
    assert len(hellos) == 1 and db.kv_get(con, "hello_sent") is True


def test_serve_survives_a_crashing_tick_and_keeps_going(settings, con, monkeypatch):
    calls = []

    def fake_ticks(services):
        calls.append(1)
        if len(calls) == 2:
            raise RuntimeError("boom")
        return {"linkedin": {"ran": None}}
    monkeypatch.setattr(cli, "run_ticks", fake_ticks)
    sleeps = []
    assert cli.serve(None, settings, 300, sleep=sleeps.append, max_ticks=3) == 0
    assert len(calls) == 3 and len(sleeps) == 3 and all(1 <= s <= 300 for s in sleeps)


def test_discover_chat_ids_returns_ids_only_and_never_leaks_the_token():
    import requests
    from hr_job_alerts.notify.telegram import NotifyError, discover_chat_ids
    TOKEN = "123456789:AAH_secret"

    class R:
        status_code = 200
        content = b"x"

        def json(self):
            return {"result": [{"message": {"chat": {"id": 42, "type": "private", "first_name": "Someone"}}},
                               {"message": {"chat": {"id": 42, "type": "private"}}}]}

    class S:
        def get(self, url, timeout=None):
            return R()
    assert discover_chat_ids(TOKEN, S()) == [{"id": 42, "type": "private"}]

    class Boom:
        def get(self, url, timeout=None):
            raise requests.ConnectionError(f"failed for url {url}")
    with pytest.raises(NotifyError) as e:
        discover_chat_ids(TOKEN, Boom())
    assert TOKEN not in str(e.value)


def test_refuses_to_run_without_the_mounted_volume(tmp_path, capsys, monkeypatch):
    monkeypatch.setenv("HRJA_REQUIRE_MOUNT", str(tmp_path))             # a plain directory, not a mount point
    rc = cli.main(["--config-dir", str(__import__("pathlib").Path(__file__).parent.parent / "config"), "--data-dir", str(tmp_path), "status"])
    assert rc == 1 and "not a mounted volume" in capsys.readouterr().err
    monkeypatch.setattr(cli.os.path, "ismount", lambda p: True)
    monkeypatch.delenv("APIFY_TOKEN", raising=False)
    assert cli.main(["--config-dir", str(__import__("pathlib").Path(__file__).parent.parent / "config"), "--data-dir", str(tmp_path), "status"]) == 0
