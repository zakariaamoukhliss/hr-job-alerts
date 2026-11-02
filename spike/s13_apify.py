"""THROWAWAY spike S13: test a hosted LinkedIn scraper on Apify. Not production code.

    python spike/s13_apify.py info                      # read-only: limits, actor pricing, input schema (free)
    python spike/s13_apify.py run LABEL KEYWORDS WINDOW_SECONDS PAGES MAX_USD OUT_DIR   # one capped, billed run

The API token comes from the APIFY_TOKEN environment variable. It is never printed, logged or written to a file.
Only allowlisted job fields are saved (no descriptions, no personal data).
"""
from __future__ import annotations

import json
import os
import sys
import time
from pathlib import Path

import requests

ACTOR = "practicaltools~linkedin-jobs"
API = "https://api.apify.com/v2"
KEEP = ("jobId", "title", "company", "location", "datePosted", "url", "discoveredAt", "labels")


def session() -> requests.Session:
    tok = os.environ.get("APIFY_TOKEN")
    if not tok:
        sys.exit("APIFY_TOKEN is not set")
    s = requests.Session()
    s.headers.update({"Authorization": f"Bearer {tok}", "User-Agent": "hr-job-alerts-spike/0.1 (personal job-alert tool)"})
    return s


def info() -> None:
    s = session()
    r = s.get(f"{API}/users/me/limits", timeout=30)
    print("limits: HTTP", r.status_code)
    if r.ok:
        d = r.json().get("data", {})
        print(json.dumps({"limits": {k: v for k, v in d.get("limits", {}).items() if "Usage" in k or "Concurrent" in k},
                          "current": d.get("current")}, indent=1)[:900])
    r = s.get(f"{API}/acts/{ACTOR}", timeout=30)
    print("actor: HTTP", r.status_code)
    if r.ok:
        d = r.json()["data"]
        print(json.dumps({"name": d.get("name"), "title": d.get("title"), "modifiedAt": d.get("modifiedAt"),
                          "stats": {k: v for k, v in (d.get("stats") or {}).items() if k in ("totalUsers", "totalUsers30Days", "totalRuns", "publicActorRunStats30Days")},
                          "pricingInfos": d.get("pricingInfos"), "defaultRunOptions": d.get("defaultRunOptions")}, indent=1)[:2500])
    r = s.get(f"{API}/acts/{ACTOR}/builds/default", timeout=30)
    print("build: HTTP", r.status_code)
    if r.ok:
        schema = json.loads(r.json()["data"].get("inputSchema") or "{}")
        for k, v in (schema.get("properties") or {}).items():
            print(f"  - {k}: type={v.get('type')} default={v.get('default')!r} enum={v.get('enum')} :: {(v.get('description') or '')[:150]}")
        print("  required:", schema.get("required"))


def run(label: str, keywords: str, window: str, pages: str, max_usd: str, out_dir: str) -> None:
    s = session()
    body = {"keywords": keywords, "location": "Morocco", "timePosted": f"r{int(window)}", "sortBy": "DD",
            "maxPages": int(pages), "fetchDescription": False, "maxRequestsPerCrawl": 10,
            "proxy": {"useApifyProxy": True, "apifyProxyGroups": ["RESIDENTIAL"]}}
    if os.environ.get("S13_EXTRA"):  # e.g. '{"linkedinParams": {"f_TPR": "r172800"}}'
        body.update(json.loads(os.environ["S13_EXTRA"]))
    t0 = time.time()
    r = s.post(f"{API}/acts/{ACTOR}/runs", params={"maxTotalChargeUsd": max_usd}, json=body, timeout=60)
    print("start: HTTP", r.status_code)
    if not r.ok:
        print(r.text[:400])
        return
    run_ = r.json()["data"]
    rid = run_["id"]
    while run_["status"] in ("READY", "RUNNING"):
        time.sleep(4)
        run_ = s.get(f"{API}/actor-runs/{rid}", timeout=30).json()["data"]
        if time.time() - t0 > 300:
            s.post(f"{API}/actor-runs/{rid}/abort", timeout=30)
            print("aborted after 300 s")
            break
    secs = round(time.time() - t0, 1)
    items = s.get(f"{API}/datasets/{run_['defaultDatasetId']}/items", params={"format": "json", "clean": "true"}, timeout=60).json()
    rows = [{k: it.get(k) for k in KEEP} for it in items]
    extra_keys = sorted({k for it in items for k in it} - set(KEEP))
    out = Path(out_dir)
    out.mkdir(parents=True, exist_ok=True)
    res = {"label": label, "input": body, "status": run_["status"], "secs": secs, "usageTotalUsd": run_.get("usageTotalUsd"),
           "chargedEventCounts": run_.get("chargedEventCounts"), "pricingInfo": run_.get("pricingInfo"),
           "n_items": len(rows), "keys_not_saved": extra_keys, "rows": rows}
    (out / f"{label}.json").write_text(json.dumps(res, ensure_ascii=False, indent=1), encoding="utf-8")
    print(f"{label}: status={run_['status']} items={len(rows)} secs={secs} usageUsd={run_.get('usageTotalUsd')} "
          f"charged={run_.get('chargedEventCounts')} other_keys_in_items={extra_keys}")


if __name__ == "__main__":
    cmd = sys.argv[1] if len(sys.argv) > 1 else ""
    if cmd == "info":
        info()
    elif cmd == "run" and len(sys.argv) == 8:
        run(*sys.argv[2:])
    else:
        sys.exit(__doc__)
