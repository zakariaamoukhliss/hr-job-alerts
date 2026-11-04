"""Location strings from LinkedIn and Indeed ('Casablanca, Casablanca-Settat, Morocco', 'Morocco', 'Casablanca-Settat, Morocco')."""
from __future__ import annotations

import re
from dataclasses import dataclass

from .titles import fold

_PREFIXES = re.compile(r"^(?:prefecture of|arrondissement de|arrondissement d|province of)\s+", re.I)
_SUFFIXES = re.compile(r"\s+(?:metropolitan area|area|region)$", re.I)
# Indeed puts the word "Remote" where the city should be (about 1% of rows). The location text keeps it, so alerts show what
# the source says, but it is not a city: nothing is classified, the city column just does not hold a non-place.
_NOT_A_CITY = {"remote", "hybrid"}


@dataclass
class LocationInfo:
    city: str | None
    country_ok: bool | None  # True: Morocco; False: another country; None: no country signal (kept, the query is scoped)


def parse_location(loc: str | None, country_tokens: list[str], regions: list[str]) -> LocationInfo:
    parts = [p.strip() for p in (loc or "").split(",") if p.strip()]
    if not parts:
        return LocationInfo(None, None)
    tokens = {fold(t) for t in country_tokens}
    last = fold(parts[-1])
    if last in tokens:
        country_ok: bool | None = True
    elif len(parts) > 1:
        country_ok = False  # a trailing country that is not Morocco, e.g. 'Paris, Ile-de-France, France'
    else:
        country_ok = None
    region_set = {fold(r) for r in regions}
    candidate = None
    if country_ok is True and len(parts) >= 2:
        first = parts[0]
        if fold(first) not in region_set and fold(first) not in tokens:
            candidate = first
    elif country_ok is None:
        candidate = parts[0] if fold(parts[0]) not in region_set else None
    if candidate:
        candidate = _SUFFIXES.sub("", _PREFIXES.sub("", candidate)).strip() or None
        if candidate and fold(candidate) in _NOT_A_CITY:
            candidate = None
    return LocationInfo(candidate, country_ok)
