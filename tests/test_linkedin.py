import pytest

from hr_job_alerts.sources.apify import ApifyError, RunResult
from hr_job_alerts.sources.base import FetchPlan, Query, SourceError
from hr_job_alerts.sources.linkedin import LinkedInApifySource
from tests.conftest import job


def test_parse_fixture(items):
    got = LinkedInApifySource.parse(items)
    ids = [p.source_job_id for p in got]
    assert len(ids) == len(set(ids)), "duplicate jobId must collapse to one posting"
    assert "li-9000000005" not in ids and all(i != "li-None" for i in ids), "records without url or id are skipped"
    p = next(p for p in got if p.source_job_id == "li-9000000003")
    assert p.url == "https://ma.linkedin.com/jobs/view/charge-de-recrutement-9000000003"   # tracking parameters stripped
    assert p.title == "Chargé de Recrutement H/F" and p.company == "Société Test"          # whitespace trimmed
    assert next(p for p in got if p.source_job_id == "li-9000000004").company is None      # confidential employer stays None
    assert p.source == "linkedin" and p.posted_date == "2026-11-02"


def test_parse_keeps_only_allowlisted_fields(items):
    for p in LinkedInApifySource.parse(items):
        assert set(p.raw) == {"jobId", "title", "company", "location", "datePosted", "url"}, "logo, source, labels etc. never kept"


def make_source(settings, run):
    class Apify:
        def run_actor(self, actor, body, *, max_charge_usd, timeout_s, poll_s):
            return run(actor, body, max_charge_usd)
    return LinkedInApifySource(settings.sources.linkedin, Apify(), 0.001, max_workers=1)


def test_input_asks_for_newest_first_a_custom_window_and_the_proxy(settings):
    seen = []
    src = make_source(settings, lambda a, b, c: seen.append((a, b, c)) or RunResult("R", "SUCCEEDED", []))
    src.fetch(FetchPlan([Query("q", "recruteur OR recruiter")], 1800, 1))
    actor, body, cap = seen[0]
    assert actor == "practicaltools~linkedin-jobs"
    assert body["linkedinParams"] == {"f_TPR": "r1800"} and body["timePosted"] == "r3600" and body["sortBy"] == "DD"
    assert body["fetchDescription"] is False, "descriptions are never requested"
    assert body["proxy"] == {"useApifyProxy": True, "apifyProxyGroups": ["RESIDENTIAL"]}, "the proxy is off unless asked for"
    assert body["keywords"] == "recruteur OR recruiter" and body["location"] == "Morocco" and body["maxPages"] == 1
    assert cap == pytest.approx(1 * 10 * 0.001 * 1.5)


def test_fetch_unions_queries_and_keeps_only_allowlisted_fields(settings, items):
    src = make_source(settings, lambda a, b, c: RunResult("R", "SUCCEEDED", items[:5]))
    got = src.fetch(FetchPlan([Query("a", "x"), Query("b", "y")], 1800, 2))
    assert len(got) == 5 and len(src.last_raw) == 5, "the same job returned by two queries counts once"
    assert all(set(r) == {"jobId", "title", "company", "location", "datePosted", "url"} for r in src.last_raw)


def test_a_failing_query_raises_but_carries_the_others_results(settings):
    def run(a, body, cap):
        if body["keywords"] == "bad":
            raise ApifyError("run ABC123 ended FAILED", "run")
        return RunResult("R", "SUCCEEDED", [job(1), job(2, "Talent Acquisition Partner")])
    src = make_source(settings, run)
    with pytest.raises(SourceError) as e:
        src.fetch(FetchPlan([Query("good", "ok"), Query("broken", "bad")], 1800, 1))
    assert "1 of 2" in str(e.value) and "broken" in str(e.value)
    assert len(e.value.partial) == 2, "results of the healthy query are not thrown away"


def test_full_pages_trigger_one_bigger_fetch(settings):
    calls = []

    def run(a, body, cap):
        calls.append(body["maxPages"])
        n = body["maxPages"] * 10
        return RunResult("R", "SUCCEEDED", [job(i) for i in range(n - 3 if len(calls) > 1 else n)])
    src = make_source(settings, run)
    got = src.fetch(FetchPlan([Query("q", "x")], 1800, 1))
    assert calls == [1, 2] and len(got) == 17


def test_when_every_query_fails_the_same_way_the_alert_says_it_once(settings):
    def run(a, body, cap):
        raise ApifyError("start run: HTTP 401 [user-or-token-not-found]: the Apify token was rejected", "auth", 401)
    src = make_source(settings, run)
    with pytest.raises(SourceError) as e:
        src.fetch(FetchPlan([Query("a", "x"), Query("b", "y"), Query("c", "z")], 1800, 1))
    msg = str(e.value)
    assert msg.count("token was rejected") == 1 and "3 of 3 LinkedIn queries failed (auth)" in msg
    assert "a:" not in msg and "b:" not in msg, "no per-query prefixes when everything failed alike"


def test_different_failures_keep_their_query_names(settings):
    def run(a, body, cap):
        if body["keywords"] == "x":
            raise ApifyError("start run: HTTP 401: rejected", "auth", 401)
        raise ApifyError("run R ended FAILED", "run")
    src = make_source(settings, run)
    with pytest.raises(SourceError) as e:
        src.fetch(FetchPlan([Query("a", "x"), Query("b", "y")], 1800, 1))
    assert "a: start run: HTTP 401" in str(e.value) and "b: run R ended FAILED" in str(e.value)
