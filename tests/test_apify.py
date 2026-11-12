import json

import pytest

from hr_job_alerts.sources.apify import ApifyClient, ApifyError

TOKEN = "apify_api_SECRET_TOKEN_VALUE"


class Resp:
    def __init__(self, status=200, data=None):
        self.status_code, self._data = status, data
        self.text = json.dumps(data)

    def json(self):
        return self._data


class Session:
    def __init__(self, script):
        self.script, self.headers, self.calls = script, {}, []

    def request(self, method, url, **kw):
        self.calls.append((method, url, kw))
        return self.script(method, url, kw)

    def post(self, url, **kw):
        return self.request("POST", url, **kw)


def happy_script(items, polls=1, final="SUCCEEDED"):
    state = {"polls": 0}

    def script(method, url, kw):
        if method == "POST" and url.endswith("/runs"):
            return Resp(201, {"data": {"id": "RUN123456", "status": "RUNNING", "defaultDatasetId": "DS1"}})
        if "/actor-runs/" in url:
            state["polls"] += 1
            return Resp(200, {"data": {"id": "RUN123456", "status": "RUNNING" if state["polls"] < polls else final,
                                       "defaultDatasetId": "DS1", "chargedEventCounts": {"job_scraped": len(items)}}})
        if "/datasets/" in url:
            return Resp(200, items)
        if url.endswith("/users/me/limits"):
            return Resp(200, {"data": {"current": {"monthlyUsageUsd": 1.234}, "limits": {"maxMonthlyUsageUsd": 5}}})
        raise AssertionError((method, url))
    return script


def client(script, **kw):
    s = Session(script)
    return ApifyClient(TOKEN, session=s, sleep=lambda x: None, **kw), s


def test_run_returns_items_with_a_spend_cap_and_the_token_only_in_a_header():
    c, s = client(happy_script([{"jobId": "1"}, {"jobId": "2"}], polls=3))
    res = c.run_actor("a~b", {"keywords": "rh"}, max_charge_usd=0.03, timeout_s=120)
    assert [i["jobId"] for i in res.items] == ["1", "2"] and res.status == "SUCCEEDED"
    start = s.calls[0]
    assert start[0] == "POST" and start[2]["params"]["maxTotalChargeUsd"] == "0.0300" and start[2]["params"]["timeout"] == 120
    assert s.headers["Authorization"] == f"Bearer {TOKEN}"
    assert all(TOKEN not in url and TOKEN not in json.dumps(kw.get("params") or {}) for _, url, kw in s.calls)


def test_month_usage():
    c, _ = client(happy_script([]))
    assert c.month_usage_usd() == pytest.approx(1.234)


@pytest.mark.parametrize("status,kind", [(401, "auth"), (403, "forbidden"), (402, "payment"), (400, "run")])
def test_start_errors_are_classified_and_never_contain_the_token(status, kind):
    c, _ = client(lambda m, u, k: Resp(status, {"error": "x"}))
    with pytest.raises(ApifyError) as e:
        c.run_actor("a~b", {}, max_charge_usd=0.01, timeout_s=60)
    assert e.value.kind == kind and TOKEN not in str(e.value)


def test_server_errors_are_retried_then_succeed():
    seq = iter([Resp(503, {}), Resp(500, {}), Resp(201, {"data": {"id": "RUN123456", "status": "SUCCEEDED", "defaultDatasetId": "DS1"}})])

    def script(m, u, k):
        if m == "POST":
            return next(seq)
        return Resp(200, [{"jobId": "1"}])
    c, s = client(script)
    assert len(c.run_actor("a~b", {}, max_charge_usd=0.01, timeout_s=60).items) == 1
    assert sum(1 for call in s.calls if call[0] == "POST") == 3


def test_persistent_server_error_raises_after_retries():
    c, s = client(lambda m, u, k: Resp(502, {}))
    with pytest.raises(ApifyError) as e:
        c.run_actor("a~b", {}, max_charge_usd=0.01, timeout_s=60)
    assert e.value.kind == "server" and len(s.calls) == 3


def test_failed_run_raises():
    c, _ = client(happy_script([], polls=1, final="FAILED"))
    with pytest.raises(ApifyError) as e:
        c.run_actor("a~b", {}, max_charge_usd=0.01, timeout_s=60)
    assert e.value.kind == "run" and "FAILED" in str(e.value)


def test_a_run_that_never_finishes_is_aborted():
    t = {"now": 0.0}

    def sleep(x):
        t["now"] += 40

    s = Session(lambda m, u, k: Resp(201, {"data": {"id": "RUN123456", "status": "RUNNING", "defaultDatasetId": "D"}})
                if m == "POST" and u.endswith("/runs") else Resp(200, {"data": {"id": "RUN123456", "status": "RUNNING", "defaultDatasetId": "D"}}))
    c = ApifyClient(TOKEN, session=s, sleep=sleep, clock=lambda: t["now"])
    with pytest.raises(ApifyError) as e:
        c.run_actor("a~b", {}, max_charge_usd=0.01, timeout_s=60)
    assert e.value.kind == "timeout" and any("/abort" in call[1] for call in s.calls)


def test_a_rejected_token_says_so_with_apifys_own_error_type_and_what_to_do():
    body = {"error": {"type": "user-or-token-not-found", "message": "User was not found or authentication token is not valid"}}
    c, _ = client(lambda m, u, k: Resp(401, body))
    with pytest.raises(ApifyError) as e:
        c.run_actor("a~b", {}, max_charge_usd=0.01, timeout_s=60)
    msg = str(e.value)
    assert e.value.kind == "auth" and "[user-or-token-not-found]" in msg and "token was rejected" in msg and "APIFY_TOKEN" in msg
    assert "credit" not in msg, "a dead token must not be blamed on the credit"
    assert TOKEN not in msg


def test_credit_and_permission_problems_are_told_apart_from_a_dead_token():
    c, _ = client(lambda m, u, k: Resp(402, {"error": {"type": "not-enough-usage", "message": "x"}}))
    with pytest.raises(ApifyError) as e402:
        c.run_actor("a~b", {}, max_charge_usd=0.01, timeout_s=60)
    assert e402.value.kind == "payment" and "credit is used up" in str(e402.value) and "[not-enough-usage]" in str(e402.value)
    c, _ = client(lambda m, u, k: Resp(403, {"error": {"type": "forbidden", "message": "x"}}))
    with pytest.raises(ApifyError) as e403:
        c.run_actor("a~b", {}, max_charge_usd=0.01, timeout_s=60)
    assert e403.value.kind == "forbidden" and "token was rejected" not in str(e403.value)


def test_a_non_json_error_body_is_not_a_problem():
    class Html(Resp):
        def json(self):
            raise ValueError("not json")
    c, _ = client(lambda m, u, k: Html(401))
    with pytest.raises(ApifyError) as e:
        c.run_actor("a~b", {}, max_charge_usd=0.01, timeout_s=60)
    assert "HTTP 401:" in str(e.value) and "[" not in str(e.value).split("HTTP 401")[1].split(":")[0]
