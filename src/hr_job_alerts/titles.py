"""Title rules: which postings are HR jobs, and which family each belongs to. Patterns live in config/search.yaml."""
from __future__ import annotations

import re
import unicodedata


def fold(s: str | None) -> str:
    """Lowercase, accents stripped, punctuation to spaces."""
    s = unicodedata.normalize("NFKD", s or "")
    s = "".join(c for c in s if not unicodedata.combining(c)).lower()
    return re.sub(r"\s+", " ", re.sub(r"[^a-z0-9&+ ]+", " ", s)).strip()


class TitleRules:
    def __init__(self, families, exclude_patterns):
        self._families = [(f.name, f.label, [re.compile(p) for p in f.patterns]) for f in families]
        self._exclude = [re.compile(p) for p in exclude_patterns]
        self.labels = {name: label for name, label, _ in self._families}

    @classmethod
    def from_settings(cls, search) -> "TitleRules":
        return cls(search.families, search.exclude_title_patterns)

    def classify(self, title: str | None) -> list[str]:
        """All matching family names in config order (primary first). [] means: not an HR title."""
        t = fold(title)
        if not t or any(x.search(t) for x in self._exclude):
            return []
        return [name for name, _, pats in self._families if any(p.search(t) for p in pats)]

    def label(self, family: str) -> str:
        return self.labels.get(family, family)
