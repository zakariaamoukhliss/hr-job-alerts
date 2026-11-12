"""Minimal Apify client: run an actor with a hard spend cap, read its dataset, read month-to-date usage.

The token travels in an Authorization header only. It is never put in a URL, a log line or an error message."""
from __future__ import annotations

import logging
import time
from dataclasses import dataclass, field

import requests

log = logging.getLogger(__name__)
API = "https://api.apify.com/v2"


class ApifyError(RuntimeError):
    def __init__(self, message: str, kind: str, status: int | None = None):
        super().__init__(message)
        self.kind = kind      # auth | payment | rate | server | run | timeout | network
        self.status = status


@dataclass
class RunResult:
    run_id: str
    status: str
    items: list[dict] = field(default_factory=list)
    charged: dict | None = None


class ApifyClient:
    def __init__(self, token: str, session: requests.Session | None = None, sleep=time.sleep, clock=time.monotonic):
        self._token = token
        self._session = session
        self._sleep, self._clock = sleep, clock

    def _s(self) -> requests.Session:
        s = self._session or requests.Session()
        s.headers.update({"Authorization": f"Bearer {self._token}", "User-Agent": "hr-job-alerts/0.1"})
        return s

    @staticmethod
    def _detail(resp) -> str:
        """Apify's own error type, e.g. 'user-or-token-not-found' (letters, digits and hyphens only), so an alert can say
        which problem it is instead of guessing. Never includes anything from the request."""
        try:
            err = resp.json().get("error")
            t = err.get("type") if isinstance(err, dict) else None
        except Exception:  # noqa: BLE001 - a body that is not JSON just means no detail
            return ""
        return f" [{t}]" if isinstance(t, str) and t.replace("-", "").replace("_", "").isalnum() and len(t) <= 60 else ""

    @classmethod
    def _raise_for(cls, status: int, what: str, resp=None) -> None:
        d = cls._detail(resp) if resp is not None else ""
        if status == 401:
            raise ApifyError(f"{what}: HTTP 401{d}: the Apify token was rejected (invalid, revoked or mistyped). "
                             "Create a new token in Apify and update APIFY_TOKEN", "auth", status)
        if status == 402:
            raise ApifyError(f"{what}: HTTP 402{d}: payment required, the plan's credit is used up", "payment", status)
        if status == 403:
            raise ApifyError(f"{what}: HTTP 403{d}: access denied (the plan's usage limit may be reached, or the token lacks permission)",
                             "forbidden", status)
        if status == 429:
            raise ApifyError(f"{what}: HTTP 429{d} (rate limited)", "rate", status)
        if status >= 500:
            raise ApifyError(f"{what}: HTTP {status}{d}", "server", status)
        if status >= 400:
            raise ApifyError(f"{what}: HTTP {status}{d}", "run", status)

    def _request(self, s, method, url, retries=2, **kw):
        """One request with a short retry on connection errors, 429 and 5xx. Error text never contains the token."""
        last = None
        for attempt in range(retries + 1):
            try:
                r = s.request(method, url, timeout=60, **kw)
            except requests.RequestException as e:
                last = ApifyError(f"network error: {type(e).__name__}", "network")
            else:
                if r.status_code == 429 or r.status_code >= 500:
                    try:
                        self._raise_for(r.status_code, f"{method} {url.split('/v2/')[-1].split('?')[0]}", r)
                    except ApifyError as e:
                        last = e
                else:
                    return r
            if attempt < retries:
                self._sleep(2 * (attempt + 1))
        raise last

    def run_actor(self, actor: str, body: dict, *, max_charge_usd: float, timeout_s: int, poll_s: float = 3) -> RunResult:
        s = self._s()
        r = self._request(s, "POST", f"{API}/acts/{actor}/runs",
                          params={"maxTotalChargeUsd": f"{max_charge_usd:.4f}", "timeout": int(timeout_s)}, json=body)
        self._raise_for(r.status_code, "start run", r)
        run = r.json()["data"]
        run_id, t0 = run["id"], self._clock()
        while run["status"] in ("READY", "RUNNING"):
            if self._clock() - t0 > timeout_s + 30:
                try:
                    s.post(f"{API}/actor-runs/{run_id}/abort", timeout=30)
                finally:
                    raise ApifyError(f"run {run_id[:6]} did not finish within {timeout_s} s", "timeout")
            self._sleep(poll_s)
            r = self._request(s, "GET", f"{API}/actor-runs/{run_id}")
            self._raise_for(r.status_code, "poll run", r)
            run = r.json()["data"]
        if run["status"] not in ("SUCCEEDED", "ABORTED"):  # FAILED, TIMED-OUT
            raise ApifyError(f"run {run_id[:6]} ended {run['status']}", "run")
        r = self._request(s, "GET", f"{API}/datasets/{run['defaultDatasetId']}/items", params={"format": "json", "clean": "true"})
        self._raise_for(r.status_code, "read items", r)
        items = r.json()
        if not isinstance(items, list):
            raise ApifyError("unexpected dataset response", "run")
        return RunResult(run_id=run_id, status=run["status"], items=items, charged=run.get("chargedEventCounts"))

    def month_usage_usd(self) -> float:
        """Month-to-date usage of the account, from the limits endpoint (it holds no secrets, unlike /users/me)."""
        r = self._request(self._s(), "GET", f"{API}/users/me/limits")
        self._raise_for(r.status_code, "read usage", r)
        return float(r.json()["data"]["current"]["monthlyUsageUsd"])
