"""THROWAWAY spike runner for Indeed and LinkedIn through the pinned JobSpy 1.1.82. Not production code.

    python spike/run_spike.py --source indeed|linkedin --out OUT_DIR

Rules enforced in code (docs/spike-plan.md): sequential, delay between queries, hard request caps per source,
first 401/403/429/challenge stops the source (no retry, no bypass), no detail pages, descriptions and emails dropped.
TZ is forced to Africa/Casablanca so JobSpy's date-only strings match what the real host would produce.
Requires: pip install python-jobspy==1.1.82
"""
from __future__ import annotations

import argparse
import os
import sys
import time

os.environ["TZ"] = "Africa/Casablanca"
time.tzset()
sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))

from pathlib import Path  # noqa: E402

from common import BudgetExceeded, Blocked, Recorder, is_morocco, sanitize_df, write_json  # noqa: E402

CAPS = {"indeed": 60, "linkedin": 30}
DELAY = {"indeed": 4, "linkedin": 10}

CORE_OR = '("recruteur" OR "recruiter" OR "talent acquisition" OR "chargé de recrutement")'
ALL_OR = ('("recruteur" OR "recruiter" OR "talent acquisition" OR "chargé de recrutement" OR "assistant RH" OR '
          '"gestionnaire de paie" OR "chargé de formation" OR "sourcer" OR "HR business partner" OR "ressources humaines")')


class Runner:
    def __init__(self, source: str, out: Path):
        from jobspy import scrape_jobs  # imported late: TZ is already set

        self.scrape_jobs = scrape_jobs
        self.source, self.out = source, out
        self.rec = Recorder(CAPS)
        self.rec.install()
        self.rec.capture_jobspy_logs()
        if source == "linkedin":
            self.rec.disable_linkedin_retry()
        self.results: dict[str, dict] = {}
        self.first = True
        self.stopped: str | None = None

    def run(self, label: str, **kw):
        if self.stopped:
            return None
        if not self.first:
            time.sleep(DELAY[self.source])
        self.first = False
        n0, l0, t0 = len(self.rec.requests), len(self.rec.logs), time.time()
        err = None
        df = None
        try:
            df = self.scrape_jobs(site_name=[self.source], country_indeed="morocco", verbose=2, **kw)
        except (BudgetExceeded, Blocked) as e:
            err = f"{type(e).__name__}: {e}"
        except Exception as e:  # noqa: BLE001 - recorded as a finding
            err = f"{type(e).__name__}: {str(e)[:300]}"
        rows = sanitize_df(df, self.source) if df is not None and len(df) else []
        res = {"label": label, "source": self.source, "params": kw, "n_rows": len(rows), "error": err,
               "n_requests": len(self.rec.requests) - n0, "secs": round(time.time() - t0, 1),
               "requests": self.rec.requests[n0:], "jobspy_logs": self.rec.logs[l0:], "rows": rows}
        self.results[label] = res
        write_json(self.out / self.source / f"{label}.json", res)
        statuses = sorted({str(r.get("status")) for r in res["requests"]})
        print(f"[{self.source}] {label}: {len(rows)} rows, {res['n_requests']} requests, statuses={statuses}"
              f"{' ERROR=' + err if err else ''}", flush=True)
        if self.source in self.rec.blocked:
            self.stopped = f"blocked: {self.rec.blocked[self.source]}"
            print(f"[{self.source}] STOP RULE: {self.stopped}", flush=True)
        elif err and err.startswith("BudgetExceeded"):
            self.stopped = err
        write_json(self.out / f"{self.source}_summary.json", {
            "source": self.source, "caps": CAPS, "request_count": self.rec.counts.get(self.source, 0),
            "stopped": self.stopped, "blocked": self.rec.blocked.get(self.source),
            "queries": {k: {"n_rows": v["n_rows"], "n_requests": v["n_requests"], "error": v["error"]} for k, v in self.results.items()}})
        return res


def morocco_n(res) -> int:
    return sum(1 for r in (res or {}).get("rows", []) if is_morocco(r.get("location")))


def indeed(out: Path) -> None:
    r = Runner("indeed", out)
    hr = "ressources humaines"
    a = r.run("S1_24h_noloc", search_term=hr, hours_old=24, results_wanted=300)
    b = r.run("S1_24h_loc", search_term=hr, hours_old=24, results_wanted=300, location="Morocco")
    loc = {"location": "Morocco"} if morocco_n(b) > morocco_n(a) else {}
    write_json(out / "indeed_location_choice.json", {"noloc_morocco_rows": morocco_n(a), "loc_morocco_rows": morocco_n(b), "chosen": loc})
    print(f"[indeed] location choice for the rest: {loc or 'none (country header only)'}", flush=True)
    r.run("S1_168h", search_term=hr, hours_old=168, results_wanted=300, **loc)
    r.run("S1_720h", search_term=hr, hours_old=720, results_wanted=300, **loc)
    for t in ("recruteur", "recruiter", "talent acquisition", "chargé de recrutement"):
        r.run(f"S2_720h_{t.replace(' ', '_')}", search_term=t, hours_old=720, results_wanted=200, **loc)
    for t in ("assistant RH", "gestionnaire de paie", "chargé de formation", "sourcer", "HR business partner"):
        r.run(f"S3_168h_{t.replace(' ', '_')}", search_term=t, hours_old=168, results_wanted=100, **loc)
    r.run("S4_168h_OR_all", search_term=ALL_OR, hours_old=168, results_wanted=300, **loc)
    r.run("S5_canary_24h_nokeyword", search_term=None, hours_old=24, results_wanted=20, **loc)
    r.run("S5_canary_168h_OR_core", search_term=CORE_OR, hours_old=168, results_wanted=100, **loc)


def linkedin(out: Path) -> None:
    r = Runner("linkedin", out)
    loc = {"location": "Morocco"}
    r.run("S6_24h_ressources_humaines", search_term="ressources humaines", hours_old=24, results_wanted=30, **loc)
    r.run("S7_168h_recruteur", search_term="recruteur", hours_old=168, results_wanted=30, **loc)
    r.run("S6_168h_ressources_humaines", search_term="ressources humaines", hours_old=168, results_wanted=50, **loc)
    r.run("S9_canary_24h_nokeyword", search_term=None, hours_old=24, results_wanted=20, **loc)
    r.run("S7_168h_recruiter", search_term="recruiter", hours_old=168, results_wanted=30, **loc)
    r.run("S7_168h_talent_acquisition", search_term="talent acquisition", hours_old=168, results_wanted=30, **loc)
    for t in ("assistant RH", "HR", "sourcer"):
        r.run(f"S8_168h_{t.replace(' ', '_')}", search_term=t, hours_old=168, results_wanted=30, **loc)
    r.run("S6_720h_ressources_humaines", search_term="ressources humaines", hours_old=720, results_wanted=75, **loc)


if __name__ == "__main__":
    ap = argparse.ArgumentParser()
    ap.add_argument("--source", required=True, choices=["indeed", "linkedin"])
    ap.add_argument("--out", required=True)
    a = ap.parse_args()
    (indeed if a.source == "indeed" else linkedin)(Path(a.out))
