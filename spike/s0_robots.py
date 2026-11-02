"""THROWAWAY spike probe S0: fetch robots.txt of the hosts we would touch. Not production code.

Usage: python spike/s0_robots.py OUT_DIR
Honest user agent, 4 s between requests, no retry. Writes OUT_DIR/robots_<host>.txt and prints status/size.
"""
import sys
import time
from pathlib import Path

import requests

UA = "hr-job-alerts-spike/0.1 (personal job-alert tool)"
HOSTS = ["www.rekrute.com", "ma.indeed.com", "apis.indeed.com", "www.linkedin.com"]


def main(out_dir: str) -> None:
    out = Path(out_dir)
    out.mkdir(parents=True, exist_ok=True)
    for i, host in enumerate(HOSTS):
        if i:
            time.sleep(4)
        url = f"https://{host}/robots.txt"
        t0 = time.time()
        try:
            r = requests.get(url, headers={"User-Agent": UA}, timeout=30)
        except requests.RequestException as e:
            print(f"{host}: ERROR {type(e).__name__}: {e}")
            continue
        (out / f"robots_{host}.txt").write_text(r.text, encoding="utf-8")
        print(f"{host}: HTTP {r.status_code}, {len(r.content)} bytes, {time.time() - t0:.1f}s, "
              f"content-type={r.headers.get('content-type')}, server={r.headers.get('server')}")


if __name__ == "__main__":
    main(sys.argv[1])
