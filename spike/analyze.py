"""THROWAWAY analysis of the spike output (allowlisted rows only). Not production code.

    python spike/analyze.py --out OUT_DIR [--rekrute spike/results/rekrute.json] [--today YYYY-MM-DD]

Prints markdown tables; also writes OUT_DIR/analysis.md. Re-runnable: it only reads the saved JSON.
"""
from __future__ import annotations

import argparse
import json
import re
import sys
from collections import Counter, defaultdict
from datetime import date, datetime
from pathlib import Path

sys.path.insert(0, str(Path(__file__).parent))
from common import classify_title, fold, is_morocco, split_location  # noqa: E402

_LEGAL = re.compile(r"\b(sarl|sa|sas|sasu|ltd|limited|inc|llc|gmbh|group|groupe|holding|maroc|morocco)\b")
_STOP = {"de", "d", "du", "des", "la", "le", "les", "l", "en", "et", "a", "au", "aux", "pour", "with", "and", "the", "of",
         "h", "f", "hf", "fh", "mf", "fm", "junior", "senior", "confirme", "confirmee", "maroc", "casablanca", "rabat",
         "tanger", "marrakech", "stage", "cdi", "cdd"}
FAM_ORDER = ["core_recruiter", "recruitment_support", "sourcing", "hr_business_partner", "hr_generalist_admin", "payroll_benefits",
             "training", "hr_management", "other_hr"]


def company_key(n):
    s = _LEGAL.sub(" ", re.sub(r"[^a-z0-9 ]+", " ", fold(n)))
    return re.sub(r"\s+", " ", s).strip()


def title_tokens(t):
    return {w for w in re.sub(r"[^a-z0-9+#. ]+", " ", fold(t)).split() if w not in _STOP and len(w) > 1}


def sim(a, b):
    ta, tb = title_tokens(a), title_tokens(b)
    return len(ta & tb) / len(ta | tb) if ta and tb else 0.0


def same_company(a, b):
    ka, kb = company_key(a), company_key(b)
    return bool(ka and kb and (ka == kb or (min(len(ka), len(kb)) >= 4 and (ka in kb or kb in ka))))


def is_dup(a, b):
    if not same_company(a["company"], b["company"]) or sim(a["title"], b["title"]) < 0.6:
        return False
    ca, cb = (a.get("city") or "").lower(), (b.get("city") or "").lower()
    return not ca or not cb or ca == cb


def pct(n, d):
    return f"{100 * n / d:.0f}%" if d else "n/a"


def load_queries(out: Path, source: str) -> dict[str, dict]:
    qs = {}
    for p in sorted((out / source).glob("*.json")) if (out / source).exists() else []:
        qs[p.stem] = json.loads(p.read_text(encoding="utf-8"))
    return qs


def norm_row(r: dict, source: str) -> dict:
    city, state, country = split_location(r.get("location"))
    fams = classify_title(r.get("title"))
    d = None
    try:
        d = date.fromisoformat((r.get("date_posted") or "")[:10])
    except ValueError:
        pass
    return {**r, "source": source, "city": city, "state": state, "country_tok": country, "morocco": is_morocco(r.get("location")),
            "families": fams, "family": fams[0] if fams else None, "date": d}


def main() -> None:
    ap = argparse.ArgumentParser()
    ap.add_argument("--out", required=True)
    ap.add_argument("--rekrute")
    ap.add_argument("--today", default=date.today().isoformat())
    a = ap.parse_args()
    out, today = Path(a.out), date.fromisoformat(a.today)
    md: list[str] = []
    P = md.append

    data: dict[str, dict[str, dict]] = {s: load_queries(out, s) for s in ("indeed", "linkedin")}
    rows_by_source: dict[str, dict[str, dict]] = {}  # source -> id -> row (union of every query)

    for source, qs in data.items():
        if not qs:
            continue
        P(f"\n## {source}: per query\n")
        P("| query | rows | requests | statuses | Morocco | HR title | cap hit | secs |")
        P("|---|---|---|---|---|---|---|---|")
        union: dict[str, dict] = {}
        for label, q in qs.items():
            rows = [norm_row(r, source) for r in q["rows"]]
            want = q["params"].get("results_wanted")
            sts = Counter(str(r.get("status")) for r in q["requests"])
            mo = sum(1 for r in rows if r["morocco"])
            hr = sum(1 for r in rows if r["families"])
            P(f"| {label} | {len(rows)} | {q['n_requests']} | {dict(sts)} | {mo} ({pct(mo, len(rows))}) | {hr} ({pct(hr, len(rows))}) | "
              f"{'yes' if want and len(rows) >= want else 'no'} | {q['secs']} |")
            for r in rows:
                union.setdefault(r["id"], r)
        rows_by_source[source] = union

        # ---- volume by family, from the union of all queries, Morocco rows with an HR title
        P(f"\n### {source}: unique Morocco postings with an HR title, union of all queries (age from date_posted)\n")
        P("| family | total | <=1 day | <=7 days | <=30 days | undated |")
        P("|---|---|---|---|---|---|")
        hr_rows = [r for r in union.values() if r["families"] and r["morocco"] is not False]
        for fam in FAM_ORDER + ["ALL"]:
            sel = hr_rows if fam == "ALL" else [r for r in hr_rows if r["family"] == fam]
            ages = [(today - r["date"]).days for r in sel if r["date"]]
            P(f"| {fam} | {len(sel)} | {sum(x <= 1 for x in ages)} | {sum(x <= 7 for x in ages)} | {sum(x <= 30 for x in ages)} | {sum(1 for r in sel if not r['date'])} |")
        P("\nBuckets use `date_posted` (date-only). Queries that hit their `results_wanted` cap make these lower bounds.")

        # ---- server-side windows for the broad S1 query
        s1 = {k: v for k, v in qs.items() if k.startswith(("S1_", "S6_"))}
        if s1:
            P(f"\n### {source}: server-side window counts for 'ressources humaines' (all rows / Morocco / HR title)\n")
            P("| query | window h | rows | Morocco | HR title |")
            P("|---|---|---|---|---|")
            for k, q in s1.items():
                rr = [norm_row(r, source) for r in q["rows"]]
                P(f"| {k} | {q['params'].get('hours_old')} | {len(rr)} | {sum(1 for r in rr if r['morocco'])} | {sum(1 for r in rr if r['families'])} |")

        # ---- is the window honoured? age of rows by date_posted for queries with hours_old
        P(f"\n### {source}: is the server-side window honoured? (age in days from date_posted)\n")
        P("| query | window h | rows | max age (days) | age histogram 0/1/2/3-7/8+ |")
        P("|---|---|---|---|---|")
        for k, q in qs.items():
            h = q["params"].get("hours_old")
            if not h:
                continue
            ages = [(today - r["date"]).days for r in (norm_row(x, source) for x in q["rows"]) if r["date"]]
            hist = [sum(x == 0 for x in ages), sum(x == 1 for x in ages), sum(x == 2 for x in ages), sum(3 <= x <= 7 for x in ages), sum(x >= 8 for x in ages)]
            P(f"| {k} | {h} | {len(q['rows'])} | {max(ages) if ages else 'n/a'} | {hist} |")

        # ---- country and city reliability
        P(f"\n### {source}: country and city reliability (all unique rows)\n")
        allr = list(union.values())
        known = sum(1 for r in allr if r["morocco"] is True)
        foreign = [r for r in allr if r["morocco"] is False]
        unk = sum(1 for r in allr if r["morocco"] is None)
        P(f"- rows: {len(allr)}; Morocco signal: {known}; foreign: {len(foreign)}; no country signal: {unk}")
        if foreign:
            P(f"- foreign country tokens: {dict(Counter(r['country_tok'] for r in foreign).most_common(6))}")
        mo = [r for r in allr if r["morocco"]]
        nocity = [r for r in mo if not r["city"]]
        P(f"- Morocco rows with an empty city (region code only, e.g. '6, MA'): {len(nocity)} of {len(mo)} ({pct(len(nocity), len(mo))})")
        P(f"- Casablanca share of Morocco rows with a city: {sum(1 for r in mo if r['city'] and fold(r['city']) == 'casablanca')} of {len(mo) - len(nocity)}")
        P(f"- top cities: {dict(Counter(r['city'] for r in mo if r['city']).most_common(8))}")
        if source == "indeed" and nocity:
            P(f"- empty-city rows whose description mentions Casablanca (transient flag): {sum(1 for r in nocity if r.get('desc_mentions_casablanca'))} of {len(nocity)}")
            P(f"- region codes on empty-city rows: {dict(Counter(r['state'] for r in nocity).most_common(6))}")

        # ---- same-source twins
        groups = defaultdict(list)
        for r in hr_rows:
            if company_key(r["company"]):
                groups[(company_key(r["company"]), " ".join(sorted(title_tokens(r["title"]))))].append(r["id"])
        twins = {k: v for k, v in groups.items() if len(v) > 1}
        P(f"\n### {source}: same-source twins (same company, same normalised title, different id; HR rows)\n")
        P(f"- groups with more than one id: {len(twins)}; extra ids: {sum(len(v) - 1 for v in twins.values())} of {len(hr_rows)} HR rows")
        P(f"- anonymous (no company) HR rows: {sum(1 for r in hr_rows if not company_key(r['company']))}; with company field literally empty: {sum(1 for r in hr_rows if not r['company'])}")

        # ---- block signatures, logs
        P(f"\n### {source}: non-200 responses, errors and JobSpy log lines\n")
        bad = [(k, r) for k, q in qs.items() for r in q["requests"] if r.get("status") != 200]
        P(f"- non-200 or failed requests: {len(bad)}")
        for k, r in bad[:8]:
            P(f"  - {k}: status={r.get('status')} {r.get('error', '')} {r.get('body_head', '')[:120]!r}")
        lg = Counter((x["level"], re.sub(r"\d+", "N", x["msg"])[:100]) for q in qs.values() for x in q["jobspy_logs"])
        for (lvl, msg), n in lg.most_common(10):
            P(f"  - JobSpy {lvl} x{n}: {msg}")
        errs = [(k, q["error"]) for k, q in qs.items() if q["error"]]
        P(f"- queries that raised: {errs or 'none'}")

    # ---- Indeed specifics: request cost, paging, OR vs union
    ind = data["indeed"]
    if ind:
        P("\n## indeed: request cost and paging\n")
        P("| query | rows | requests | per-request results | next_cursor |")
        P("|---|---|---|---|---|")
        for k, q in ind.items():
            P(f"| {k} | {q['n_rows']} | {q['n_requests']} | {[r.get('results') for r in q['requests']]} | {[r.get('next_cursor') for r in q['requests']]} |")
        win168 = [k for k in ind if "_168h" in k and "OR" not in k]
        union168 = {r["id"] for k in win168 for r in ind[k]["rows"] if classify_title(r["title"])}
        for k in [k for k in ind if "OR" in k and "_168h" in k]:
            orset = {r["id"] for r in ind[k]["rows"] if classify_title(r["title"])}
            P(f"\n- {k}: {len(orset)} HR-title ids; single-term 168h union has {len(union168)}; in both {len(orset & union168)}; "
              f"only in OR {len(orset - union168)}; only in union {len(union168 - orset)} (recall of the OR query: {pct(len(orset & union168), len(union168))})")

    # ---- LinkedIn specifics: paging
    li = data["linkedin"]
    if li:
        P("\n## linkedin: requests (start offsets, cards per page)\n")
        P("| query | start values | cards per page | statuses | total rows |")
        P("|---|---|---|---|---|")
        for k, q in li.items():
            P(f"| {k} | {[r.get('params', {}).get('start') for r in q['requests']]} | {[r.get('cards') for r in q['requests']]} | "
              f"{[r.get('status') for r in q['requests']]} | {q['n_rows']} |")

    # ---- canaries
    P("\n## canary candidates\n")
    for source, qs in data.items():
        for k, q in qs.items():
            if "canary" in k:
                rr = [norm_row(r, source) for r in q["rows"]]
                P(f"- {source} {k}: {len(rr)} rows, Morocco {sum(1 for r in rr if r['morocco'])}, HR title {sum(1 for r in rr if r['families'])}, requests {q['n_requests']}")

    # ---- Rekrute (run by the user)
    rk_rows: dict[str, dict] = {}
    if a.rekrute and Path(a.rekrute).exists():
        rk = json.loads(Path(a.rekrute).read_text(encoding="utf-8"))
        P("\n## rekrute (probe run by the user)\n")
        P(f"- run date {rk.get('run_date')}, requests {len(rk['requests'])}, stopped: {rk.get('stopped')}")
        P(f"- statuses: {dict(Counter(str(r.get('status')) for r in rk['requests']))}")
        P(f"- HR filter candidates: {rk['hr_candidates']}")
        for name, pages in rk["walks"].items():
            cards = [c for p in pages for c in p["cards"]]
            ds = [d for d in (datetime.strptime(c["published"], "%d/%m/%Y").date() for c in cards if c.get("published")) if d]
            rk_today = date.fromisoformat(rk["run_date"])
            P(f"- walk {name}: {len(pages)} pages, {len(cards)} cards, Morocco {sum(1 for c in cards if (c.get('country') or '').lower() == 'maroc')}, "
              f"<=1d {sum((rk_today - d).days <= 1 for d in ds)}, <=7d {sum((rk_today - d).days <= 7 for d in ds)}, <=30d {sum((rk_today - d).days <= 30 for d in ds)}")
            order = [datetime.strptime(c["published"], "%d/%m/%Y").date() for c in cards if c.get("published")]
            P(f"  - published dates non-increasing across the walk: {all(x >= y for x, y in zip(order, order[1:]))} (first 12: {[d.isoformat() for d in order[:12]]})")
            for c in cards:
                rows_ = {"id": c["id"], "source": "rekrute", "title": c["title"], "company": c["company"], "city": c["city"],
                         "morocco": (c.get("country") or "").lower() == "maroc", "families": classify_title(c["title"]),
                         "date": datetime.strptime(c["published"], "%d/%m/%Y").date() if c.get("published") else None}
                rows_["family"] = rows_["families"][0] if rows_["families"] else None
                rk_rows[c["id"]] = rows_
        st = rk.get("sort_test", {})
        if st.get("alt_cards"):
            alt = [datetime.strptime(c["published"], "%d/%m/%Y").date() for c in st["alt_cards"] if c.get("published")]
            P(f"- sort test: o={st.get('alt_o')} first-page dates {[d.isoformat() for d in alt]}; control options: {st.get('sort_control_options')}")
        hr = [r for r in rk_rows.values() if r["families"] and r["morocco"]]
        P(f"- HR-title Morocco rows: {len(hr)}; by family: {dict(Counter(r['family'] for r in hr))}")
        rows_by_source["rekrute"] = rk_rows

    # ---- cross-source overlap
    P("\n## cross-source overlap (HR-title, Morocco-compatible rows; company + title similarity >= 0.6 + compatible city)\n")
    srcs = [s for s in rows_by_source if rows_by_source[s]]
    pools = {s: [r for r in rows_by_source[s].values() if r["families"] and r["morocco"] is not False and company_key(r["company"])] for s in srcs}
    for i, s1_ in enumerate(srcs):
        for s2_ in srcs[i + 1:]:
            pairs = [(x, y) for x in pools[s1_] for y in pools[s2_] if is_dup(x, y)]
            P(f"- {s1_} x {s2_}: {len(pairs)} matched pairs (pools {len(pools[s1_])} / {len(pools[s2_])})")
            for x, y in pairs[:12]:
                P(f"  - {x['company']!r}: {x['title']!r} ~ {y['title']!r}")

    # ---- samples to eyeball precision
    P("\n## title samples per family (for precision review)\n")
    for source, union in rows_by_source.items():
        by_fam = defaultdict(list)
        for r in union.values():
            if r["family"] and r["morocco"] is not False:
                by_fam[r["family"]].append(r["title"])
        for fam in FAM_ORDER:
            ts = sorted(set(by_fam[fam]))
            P(f"- {source} / {fam} ({len(by_fam[fam])}): {ts[:8]}")
    for source, qs in data.items():
        if "S1_168h" in qs or "S6_168h_ressources_humaines" in qs:
            q = qs.get("S1_168h") or qs.get("S6_168h_ressources_humaines")
            miss = [r["title"] for r in q["rows"] if not classify_title(r["title"])]
            P(f"- {source} broad 168h query, titles that did NOT pass the HR rules ({len(miss)}): {sorted(set(miss))[:25]}")

    text = "\n".join(md)
    print(text)
    (out / "analysis.md").write_text(text, encoding="utf-8")


if __name__ == "__main__":
    main()
