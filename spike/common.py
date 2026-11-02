"""THROWAWAY spike helpers. Not production code; nothing imports this from src/.

Privacy rule (CLAUDE.md principle 1): only ALLOWLISTED fields leave this module. `description` and `emails` are dropped
on arrival. For Indeed one transient yes/no is derived from the description ("mentions Casablanca") and the text is
discarded.
"""
from __future__ import annotations

import json
import logging
import re
import time
import unicodedata
from datetime import datetime, timezone
from pathlib import Path
from urllib.parse import parse_qs, urlparse

ALLOWED_FIELDS = ("id", "site", "title", "company", "location", "date_posted", "job_url")
SOURCE_BY_HOST = {"apis.indeed.com": "indeed", "www.linkedin.com": "linkedin"}
STOP_STATUSES = {401, 403, 429}


def fold(s: str | None) -> str:
    """Lowercase, accents stripped, punctuation to spaces."""
    s = unicodedata.normalize("NFKD", s or "")
    s = "".join(c for c in s if not unicodedata.combining(c)).lower()
    return re.sub(r"\s+", " ", re.sub(r"[^a-z0-9&+ ]+", " ", s)).strip()


# ---------------------------------------------------------------- title families (draft; the spike corrects them)
# Order matters: the first matching family is the primary one. All patterns run on fold()ed titles.
_NAME = r"(?:assistant|assistante|charge|chargee|gestionnaire|collaborateur|collaboratrice|technicien|technicienne|agent|administrateur|administratrice|responsable|manager|officer|specialist|coordinat\w+|conseiller|conseillere)"
FAMILIES: list[tuple[str, list[str]]] = [
    ("recruitment_support", [
        r"\b(?:assistant|assistante|coordinat\w+|coordinator|support)\b.{0,25}\b(?:recrutement|recruitment|recruiting|talent acquisition)\b",
        r"\b(?:recruitment|recruiting|talent acquisition)\b.{0,15}\b(?:assistant|coordinator|coordinateur|coordinatrice|admin)\b",
    ]),
    ("core_recruiter", [
        r"\brecruteu(?:r|se)s?\b", r"\brecruiters?\b", r"\btalent acquisition\b",
        r"\b(?:charge|chargee)s? (?:de |du |des )?recrutement", r"\bresponsables? (?:du |de |des )?recrutement",
        r"\bgestionnaires? (?:de |du |des )?recrutement", r"\bconsultants? (?:en |de |du )?recrutement",
        r"\brecruitment (?:specialist|consultant|manager|partner|officer|lead|advisor)\b",
        r"\bheads? of (?:talent|recruitment)\b", r"\bresponsables? talent\b", r"\bta (?:specialist|partner|manager|lead)\b",
        r"\b(?:rh|hr|ressources? humaines?)\b.{0,20}\brecrutement\b", r"\brecrutement\b.{0,20}\b(?:rh|hr|ressources? humaines?)\b",
        r"^recrutement\b(?! d (?:un|une)\b)(?! massif)",
        r"\b(?:charge|chargee|consultants?|responsables?|specialistes?|gestionnaires?|attache|attachee)s?\b.{0,25}\brecrutement\b",
    ]),
    ("sourcing", [r"\bsourc(?:eu(?:r|se)|er)s?\b", r"\btalent sourc"]),
    ("hr_business_partner", [r"\bhr business partner\b", r"\bhrbp\b", r"\bbusiness partner (?:rh|ressources? humaines?|hr)\b",
                             r"\bpartenaire (?:rh|ressources? humaines?)\b"]),
    ("payroll_benefits", [r"\bpaie\b", r"\bpayroll\b", r"\bremuneration\b", r"\bc ?& ?b\b", r"\bcompensation (?:and|&) benefits\b",
                          r"\bavantages sociaux\b"]),
    ("training", [r"\b(?:charge|chargee|responsable|gestionnaire|coordinateur|coordinatrice|manager|specialist|assistant|assistante)s?\b.{0,20}\bformations?\b",
                  r"\bl ?& ?d\b", r"\blearning (?:and|&) development\b", r"\btraining (?:manager|specialist|coordinator)\b"]),
    ("hr_management", [r"\bdrh\b", r"\bdirecteu?r(?:trice)? (?:des )?(?:rh|ressources? humaines?)\b", r"\bresponsables? (?:des |de la |du )?(?:rh|ressources? humaines?)\b",
                       r"\bhr (?:manager|director|head)\b", r"\bhead of (?:hr|human resources|people)\b", r"\bhuman resources (?:manager|director|head)\b", r"\brrh\b"]),
    ("hr_generalist_admin", [r"\bgeneralistes? (?:rh|hr|ressources? humaines?)\b", r"\bhr (?:generalist|assistant|officer|administrator|admin|coordinator|specialist|advisor|executive|intern)\b",
                             rf"\b{_NAME}s?\b.{{0,25}}\b(?:rh|ressources? humaines?|hr|du personnel)\b", r"\badministration du personnel\b",
                             r"\bstage.{0,15}\b(?:rh|ressources? humaines?)\b", r"\b(?:rh|ressources? humaines?)\b.{0,15}\bstage"]),
    ("other_hr", [r"\bemployer branding\b", r"\brelations sociales\b", r"\btalent management\b", r"\bpeople (?:and|&) culture\b",
                  r"\bpeople partner\b", r"\bpeople (?:strategy|operations|experience|team)\b", r"\bressources? humaines?\b", r"\bhuman resources\b", r"\brh\b", r"\bhr\b"]),
]
# Job ads that merely announce a hire for some other role, e.g. public-sector competitions.
EXCLUDE = [re.compile(p) for p in (r"\bconcours\b", r"\brecrutement d (?:un|une)\b", r"\brecrutement (?:massif|en masse)\b")]
_COMPILED = [(name, [re.compile(p) for p in pats]) for name, pats in FAMILIES]


def classify_title(title: str | None) -> list[str]:
    """All matching families, primary first. [] = not an HR title by these rules."""
    t = fold(title)
    if any(x.search(t) for x in EXCLUDE):
        return []
    return [name for name, pats in _COMPILED if any(p.search(t) for p in pats)]


# ---------------------------------------------------------------- location parsing
def split_location(loc: str | None) -> tuple[str | None, str | None, str | None]:
    """JobSpy location string -> (city, region_code_or_state, country_token). '6, MA' -> (None, '6', 'MA')."""
    if not loc:
        return None, None, None
    parts = [p.strip() for p in loc.split(",") if p.strip()]
    if not parts:
        return None, None, None
    country = parts[-1] if len(parts) > 1 else None
    rest = parts[:-1] if len(parts) > 1 else parts
    city = rest[0] if rest and not rest[0].isdigit() else None
    state = rest[1] if len(rest) > 1 else (rest[0] if rest and rest[0].isdigit() else None)
    return city, state, country


def is_morocco(loc: str | None) -> bool | None:
    """True / False when a country signal exists, None when it does not."""
    city, state, country = split_location(loc)
    for tok in (country, state, city):
        f = fold(tok)
        if f in ("ma", "morocco", "maroc"):
            return True
    if country:
        return False
    return None


# ---------------------------------------------------------------- request log, budgets, stop rules
class BudgetExceeded(Exception):
    pass


class Blocked(Exception):
    pass


class Recorder:
    """Hooks requests.Session.send and the JobSpy loggers. One instance per process."""

    def __init__(self, caps: dict[str, int]):
        self.caps = caps
        self.requests: list[dict] = []
        self.logs: list[dict] = []
        self.blocked: dict[str, dict] = {}
        self.counts: dict[str, int] = {}

    # -- hooks
    def install(self) -> None:
        import requests
        from bs4 import BeautifulSoup

        orig_send = requests.Session.send
        me = self

        def send(session, request, **kw):
            host = urlparse(request.url).netloc
            src = SOURCE_BY_HOST.get(host)
            if src is None:
                return orig_send(session, request, **kw)
            if src in me.blocked:
                raise Blocked(f"{src} already blocked: {me.blocked[src]}")
            if me.counts.get(src, 0) >= me.caps.get(src, 0):
                raise BudgetExceeded(f"{src}: request cap {me.caps.get(src)} reached")
            me.counts[src] = me.counts.get(src, 0) + 1
            t0 = time.time()
            rec = {"src": src, "ts": datetime.now(timezone.utc).isoformat(timespec="seconds"), "method": request.method,
                   "host": host, "path": urlparse(request.url).path}
            try:
                resp = orig_send(session, request, **kw)
            except Exception as e:  # noqa: BLE001 - recorded, then re-raised
                rec.update(status=None, error=f"{type(e).__name__}: {str(e)[:160]}", secs=round(time.time() - t0, 2))
                me.requests.append(rec)
                raise
            rec.update(status=resp.status_code, bytes=len(resp.content), secs=round(time.time() - t0, 2),
                       server=resp.headers.get("server"), ctype=(resp.headers.get("content-type") or "")[:40],
                       retry_after=resp.headers.get("retry-after"), cf_mitigated=resp.headers.get("cf-mitigated"))
            if src == "linkedin":
                q = {k: v[0] for k, v in parse_qs(urlparse(request.url).query).items()}
                rec["params"] = {k: q.get(k) for k in ("keywords", "location", "f_TPR", "start", "distance") if k in q}
                if resp.status_code == 200:
                    rec["cards"] = len(BeautifulSoup(resp.text, "html.parser").find_all("div", class_="base-search-card"))
            elif src == "indeed":
                body = request.body.decode() if isinstance(request.body, (bytes, bytearray)) else (request.body or "")
                try:
                    q = json.loads(body).get("query", "")
                except ValueError:
                    q = body
                m = lambda pat: (re.search(pat, q) or [None, None])[1]  # noqa: E731
                rec["params"] = {"what": m(r'what: "((?:[^"\\]|\\.)*)"'), "where": m(r'where: "([^"]*)"'),
                                 "radius": m(r"radius: (\w+)"), "start_h": m(r'start: "(\d+)h"'), "cursor": bool(m(r'cursor: "([^"]*)"'))}
                if resp.status_code == 200:
                    try:
                        data = resp.json()
                        js = (data.get("data") or {}).get("jobSearch") or {}
                        rec["results"] = len(js.get("results") or [])
                        rec["next_cursor"] = bool((js.get("pageInfo") or {}).get("nextCursor"))
                        if data.get("errors"):
                            rec["graphql_errors"] = str(data["errors"])[:200]
                    except ValueError:
                        rec["json_error"] = True
            if resp.status_code in STOP_STATUSES or (resp.status_code != 200 and "just a moment" in resp.text[:2000].lower()):
                rec["body_head"] = resp.text[:200]
                me.blocked[src] = {"status": resp.status_code, "path": rec["path"], "after_requests": me.counts[src]}
            elif resp.status_code >= 400:
                rec["body_head"] = resp.text[:200]
            me.requests.append(rec)
            return resp

        requests.Session.send = send

    def capture_jobspy_logs(self) -> None:
        """JobSpy loggers set propagate=False, so the handler goes on the loggers themselves."""
        me = self

        class H(logging.Handler):
            def emit(self, record):
                me.logs.append({"ts": datetime.now(timezone.utc).isoformat(timespec="seconds"), "logger": record.name,
                                "level": record.levelname, "msg": record.getMessage()[:300]})

        for name in ("JobSpy:Indeed", "JobSpy:LinkedIn"):
            lg = logging.getLogger(name)
            lg.handlers = [H()]
            lg.setLevel(logging.INFO)

    def disable_linkedin_retry(self) -> None:
        """JobSpy's LinkedIn session retries 429/5xx up to 3 times with backoff inside urllib3 (below our hook).
        The stop rule says no retry on a block, so switch it off and let JobSpy see the first response as it is."""
        import jobspy.util as ju
        from urllib3.util.retry import Retry

        ju.Retry = lambda **kw: Retry(total=0, raise_on_status=False)


def write_json(path: Path, obj) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(json.dumps(obj, ensure_ascii=False, indent=1, default=str), encoding="utf-8")


def sanitize_df(df, source: str) -> list[dict]:
    """DataFrame from scrape_jobs -> allowlisted rows. Drops `description` and `emails` for good."""
    rows = []
    for rec in df.to_dict("records"):
        row = {k: (None if _isnull(rec.get(k)) else str(rec.get(k))) for k in ALLOWED_FIELDS}
        if source == "indeed":
            desc = rec.get("description")
            text = fold(desc) if isinstance(desc, str) else ""
            row["desc_mentions_casablanca"] = bool(re.search(r"\bcasablanca\b|\bcasa\b", text))  # transient flag only
        rows.append(row)
    return rows


def _isnull(v) -> bool:
    try:
        return v is None or v != v  # NaN
    except Exception:  # noqa: BLE001
        return False
