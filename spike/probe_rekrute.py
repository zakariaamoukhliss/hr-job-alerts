"""THROWAWAY Rekrute probe, to be run BY THE USER (not by Claude). Not production code.

Why the user runs it: rekrute.com/robots.txt names Claude's agents (ClaudeBot, Claude-User, Claude-SearchBot) with
`Disallow: /offres.html`, so Claude does not fetch that path. See docs/decisions.md.

Run from your own machine or from Railway:

    pip install requests beautifulsoup4
    python spike/probe_rekrute.py

It writes spike/results/rekrute.json (allowlisted fields only: no descriptions, no personal data). Commit and push that
file, or send it to Claude. About 25 to 40 requests, one at a time, 5 s apart, honest user agent, stops at the first
401/403/429 or challenge page. It does not retry and does not try to get around a block.

What it answers: the HR / recruiting filter IDs, whether `o=1` sorts by date, how many HR offers are in Morocco over
24 h / 7 d / 30 d, which country and city fields look like.
"""
from __future__ import annotations

import argparse
import json
import re
import sys
import time
from datetime import date, datetime, timedelta, timezone
from pathlib import Path
from urllib.parse import unquote, urljoin

import requests
from bs4 import BeautifulSoup

BASE = "https://www.rekrute.com"
UA = "hr-job-alerts-spike/0.1 (personal job-alert tool)"
TITLE_RE = re.compile(r"^(?P<title>.*?)\s*\|\s*(?P<city>[^|()]*?)\s*\((?P<country>[^)]*)\)\s*$")
HR_LABEL = re.compile(r"ressources? humaines?|\brh\b|recrutement|paie\b|formation", re.I)
STRICT_HR = re.compile(r"ressources? humaines?|\brh\b|recrutement", re.I)


def ddmmyyyy(s: str | None) -> date | None:
    try:
        return datetime.strptime((s or "").strip(), "%d/%m/%Y").date()
    except ValueError:
        return None


def labelled(card, label: str) -> str | None:
    for li in card.find_all("li"):
        t = li.get_text(" ", strip=True)
        if t.lower().startswith(label.lower()):
            return t.split(":", 1)[1].strip() if ":" in t else None
    return None


def parse_card(card) -> dict | None:
    """Adapted from job-radar's sources/rekrute.py. The description excerpt is deliberately NOT kept."""
    jid = card.get("id")
    a = card.select_one("a.titreJob") or card.select_one("h2 a[href*='offre-emploi']")
    if not jid or not a:
        return None
    raw_title = re.sub(r"\s+", " ", a.get_text(" ", strip=True))
    m = TITLE_RE.match(raw_title)
    title, city, country = (m["title"], m["city"], m["country"]) if m else (raw_title, None, None)
    company = None
    link = card.select_one("a[href*='emploi-recrutement-']")
    if link:
        img = link.find("img")
        company = (img.get("alt") or img.get("title") or "").strip() if img else None
    dates = [s.get_text(strip=True) for s in card.select("em.date span")]
    return {
        "id": f"rk-{jid}", "url": urljoin(BASE, a["href"].split("?")[0]), "title": title.strip(), "company": company or None,
        "city": (city or "").strip() or None, "country": (country or "").strip() or None,
        "published": dates[0] if dates else None, "expires": dates[1] if len(dates) > 1 else None,
        "contract": labelled(card, "Type de contrat proposé"), "sector": labelled(card, "Secteur d'activité"),
        "function": labelled(card, "Fonction"),
    }


def parse_page(html: str) -> tuple[list[dict], bool]:
    soup = BeautifulSoup(html, "html.parser")
    cards = [parse_card(li) for li in soup.select("li.post-id")]
    return [c for c in cards if c], soup.select_one("a.next") is not None


def harvest_filters(html: str) -> dict:
    """Everything on the page that maps a filter id to a label: <select>s, checkboxes/radios, and the sector/function
    links on the cards (these also work on pages that have no filter form)."""
    soup = BeautifulSoup(html, "html.parser")
    out: dict = {"selects": [], "inputs": [], "card_links": {"sectorId": {}, "positionId": {}}}
    for sel in soup.find_all("select"):
        out["selects"].append({"name": sel.get("name"), "id": sel.get("id"), "options": [
            {"value": o.get("value"), "text": o.get_text(" ", strip=True)} for o in sel.find_all("option")][:400]})
    for inp in soup.find_all("input", {"type": ["checkbox", "radio"]})[:600]:
        lab = None
        if inp.get("id"):
            lb = soup.find("label", {"for": inp["id"]})
            lab = lb.get_text(" ", strip=True) if lb else None
        if not lab and inp.parent is not None:
            lab = inp.parent.get_text(" ", strip=True)[:80]
        out["inputs"].append({"name": inp.get("name"), "value": inp.get("value"), "label": lab})
    for a in soup.find_all("a", href=True):
        href = unquote(a["href"])
        for kind in ("sectorId", "positionId"):
            m = re.search(kind + r"\[\d+\]=(\d+)", href)
            if m and a.get_text(strip=True):
                labels = out["card_links"][kind].setdefault(m.group(1), [])  # one id can carry several link texts
                text = a.get_text(" ", strip=True)
                if text not in labels:
                    labels.append(text)
    return out


def hr_candidates(filters: dict) -> list[tuple[str, str, str]]:
    """(kind, id, label) for filter entries whose label looks HR-related."""
    found: dict[tuple[str, str], str] = {}
    for kind, mapping in filters["card_links"].items():
        for fid, labels in mapping.items():
            for label in labels:
                if HR_LABEL.search(label):
                    found[(kind, fid)] = label
                    break
    for sel in filters["selects"]:
        kind = "positionId" if "position" in (sel["name"] or "").lower() else "sectorId" if "sector" in (sel["name"] or "").lower() else None
        for o in sel["options"] if kind else []:
            if o["value"] and HR_LABEL.search(o["text"] or ""):
                found[(kind, o["value"])] = o["text"]
    for inp in filters["inputs"]:
        n = (inp["name"] or "").lower()
        kind = "positionId" if "position" in n else "sectorId" if "sector" in n else None
        if kind and inp["value"] and HR_LABEL.search(inp["label"] or ""):
            found[(kind, inp["value"])] = inp["label"]
    return [(k, i, lab) for (k, i), lab in sorted(found.items())]


class Fetcher:
    def __init__(self, delay: float, cap: int):
        self.s = requests.Session()
        self.s.headers.update({"User-Agent": UA, "Accept-Language": "fr-FR,fr;q=0.9,en;q=0.8"})
        self.delay, self.cap, self.log, self.stopped = delay, cap, [], None

    def get(self, url: str) -> str | None:
        if self.stopped or len(self.log) >= self.cap:
            self.stopped = self.stopped or f"request cap {self.cap} reached"
            return None
        if self.log:
            time.sleep(self.delay)
        t0 = time.time()
        try:
            r = self.s.get(url, timeout=30)
        except requests.RequestException as e:
            self.log.append({"url": url, "status": None, "error": f"{type(e).__name__}: {str(e)[:160]}"})
            self.stopped = f"network error: {type(e).__name__}"
            return None
        rec = {"url": url, "status": r.status_code, "bytes": len(r.content), "secs": round(time.time() - t0, 2),
               "server": r.headers.get("server"), "retry_after": r.headers.get("retry-after")}
        self.log.append(rec)
        print(f"[rekrute] HTTP {r.status_code} {len(r.content)}B {url}", flush=True)
        challenge = r.status_code != 200 and "just a moment" in r.text[:2000].lower()
        if r.status_code in (401, 403, 429) or challenge:
            rec["body_head"] = r.text[:200]
            self.stopped = f"STOP RULE: HTTP {r.status_code}{' challenge page' if challenge else ''} on {url}"
            return None
        if r.status_code != 200:
            rec["body_head"] = r.text[:200]
            return None
        return r.text


def main() -> int:
    ap = argparse.ArgumentParser()
    ap.add_argument("--out", default=str(Path(__file__).parent / "results" / "rekrute.json"))
    ap.add_argument("--delay", type=float, default=5.0)
    ap.add_argument("--max-requests", type=int, default=40)
    ap.add_argument("--max-pages-per-filter", type=int, default=15)
    ap.add_argument("--filter", action="append", default=[], metavar="KIND=ID",
                    help="walk this filter directly, e.g. positionId=12 (skips discovery if given)")
    ap.add_argument("--base", default=BASE, help="testing only: point at a local mock server")
    ap.add_argument("--html-dir", default=None, help="optional: keep raw HTML pages here (not for committing)")
    a = ap.parse_args()
    globals()["BASE"] = a.base.rstrip("/")
    f = Fetcher(a.delay, a.max_requests)
    today = date.today()
    cutoff = today - timedelta(days=30)
    res: dict = {"run_date": today.isoformat(), "run_ts_utc": datetime.now(timezone.utc).isoformat(timespec="seconds"),
                 "user_agent": UA, "unfiltered": {}, "filters": {}, "hr_candidates": [], "walks": {}, "sort_test": {}}

    def save_html(name, html):
        if a.html_dir and html:
            Path(a.html_dir).mkdir(parents=True, exist_ok=True)
            (Path(a.html_dir) / f"{name}.html").write_text(html, encoding="utf-8")

    # 1. unfiltered pages 1 and 2: filter UI, card links, default sort
    for p in (1, 2):
        html = f.get(f"{BASE}/offres.html?s=1&p={p}&o=1")
        if html is None:
            break
        save_html(f"unfiltered_p{p}", html)
        cards, has_next = parse_page(html)
        res["unfiltered"][f"p{p}"] = {"cards": cards, "has_next": has_next}
        if p == 1:
            res["filters"] = harvest_filters(html)
    cands = hr_candidates(res["filters"]) if res["filters"] else []

    # 2. no HR id visible yet: widen the label harvest over a few more unfiltered pages
    extra = 2
    while not a.filter and not any(STRICT_HR.search(c[2]) for c in cands) and extra < 9 and not f.stopped:
        extra += 1
        html = f.get(f"{BASE}/offres.html?s=1&p={extra}&o=1")
        if html is None:
            break
        more = harvest_filters(html)
        for kind in ("sectorId", "positionId"):
            for fid, labs in more["card_links"][kind].items():
                cur = res["filters"]["card_links"][kind].setdefault(fid, [])
                cur.extend(lab for lab in labs if lab not in cur)
        cands = hr_candidates(res["filters"])
    res["hr_candidates"] = [{"kind": k, "id": i, "label": lab} for k, i, lab in cands]

    # 3. walk the HR-filtered listing, newest first as far as `o=1` allows
    chosen = [(k, i, lab) for k, i, lab in cands if STRICT_HR.search(lab)][:3]
    if a.filter:
        chosen = [(x.split("=")[0], x.split("=")[1], "manual") for x in a.filter if "=" in x]
    for kind, fid, lab in chosen:
        pages = []
        for p in range(1, a.max_pages_per_filter + 1):
            html = f.get(f"{BASE}/offres.html?s=1&p={p}&o=1&{kind}%5B0%5D={fid}")
            if html is None:
                break
            save_html(f"{kind}_{fid}_p{p}", html)
            cards, has_next = parse_page(html)
            pages.append({"page": p, "cards": cards})
            dates = [d for d in (ddmmyyyy(c["published"]) for c in cards) if d]
            if not cards or not has_next or (dates and max(dates) < cutoff):
                break
        res["walks"][f"{kind}={fid} ({lab})"] = pages

    # 4. sort test: one page with another `o` value taken from the page's own sort control, else o=2
    alt = "2"
    for sel in res["filters"].get("selects", []):
        if (sel["name"] or "").lower() in ("o", "order", "sort", "sorter", "tri"):
            vals = [o["value"] for o in sel["options"] if o["value"] and o["value"] != "1"]
            alt = vals[0] if vals else alt
            res["sort_test"]["sort_control_options"] = sel["options"]
    url_alt = f"{BASE}/offres.html?s=1&p=1&o={alt}" + (f"&{chosen[0][0]}%5B0%5D={chosen[0][1]}" if chosen else "")
    html = f.get(url_alt)
    if html is not None:
        res["sort_test"]["alt_o"] = alt
        res["sort_test"]["alt_cards"] = parse_page(html)[0]

    res["requests"] = f.log
    res["stopped"] = f.stopped
    out = Path(a.out)
    out.parent.mkdir(parents=True, exist_ok=True)
    out.write_text(json.dumps(res, ensure_ascii=False, indent=1), encoding="utf-8")
    n_cards = sum(len(p["cards"]) for w in res["walks"].values() for p in w)
    print(f"requests: {len(f.log)}  HR filters found: {len(res['hr_candidates'])}  filtered cards: {n_cards}  stopped: {f.stopped}")
    print(f"wrote {out}")
    return 0


if __name__ == "__main__":
    sys.exit(main())
