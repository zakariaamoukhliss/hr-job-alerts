"""Loud-but-not-spammy failure handling (principle 4). Zero NEW postings is normal; what alerts is a source that is
failing, or silently returning nothing at all in a wide audit sweep."""
from __future__ import annotations

from datetime import datetime

from .storage import db
from .timeutil import iso, parse_iso


class Health:
    def __init__(self, con, source: str, cfg, now: datetime):
        self.con, self.source, self.cfg, self.now = con, source, cfg, now
        self.key = f"health:{source}"
        self.name = {"linkedin": "LinkedIn", "indeed": "Indeed", "rekrute": "Rekrute"}.get(source, source)

    def _state(self) -> dict:
        return db.kv_get(self.con, self.key, {"consecutive_failures": 0, "alerted_at": None, "empty_audits": 0})

    def _save(self, s: dict) -> None:
        db.kv_set(self.con, self.key, s, self.now)

    def _may_alert(self, s: dict) -> bool:
        if s["alerted_at"] is None:
            return True
        return (self.now - parse_iso(s["alerted_at"])).total_seconds() >= self.cfg.repeat_hours * 3600

    def failure(self, error: str) -> str | None:
        """Call after a failed or partial poll. Returns an alert message when one is due, else None."""
        s = self._state()
        s["consecutive_failures"] += 1
        msg = None
        if s["consecutive_failures"] >= self.cfg.after_consecutive and self._may_alert(s):
            s["alerted_at"] = iso(self.now)
            msg = f"⚠️ {self.name} polling is failing ({s['consecutive_failures']} polls in a row). Last error: {error[:300]}"
        self._save(s)
        return msg

    def success(self) -> str | None:
        """Call after a fully successful poll. Returns a recovery message if an alert had been sent."""
        s = self._state()
        was = s["alerted_at"] is not None
        n = s["consecutive_failures"]
        s.update(consecutive_failures=0, alerted_at=None if s["empty_audits"] == 0 else s["alerted_at"])
        self._save(s)
        return f"✅ {self.name} polling is back after {n} failed polls." if was and n else None

    def audit_items(self, n_items: int) -> str | None:
        """A wide audit sweep that returns nothing at all, repeatedly, is a silent block until proven otherwise."""
        s = self._state()
        if n_items > 0:
            recovered = s["empty_audits"] >= self.cfg.empty_audits_before_alert and s["alerted_at"] is not None
            s.update(empty_audits=0, alerted_at=None if recovered else s["alerted_at"])
            self._save(s)
            return f"✅ {self.name} is returning postings again." if recovered else None
        s["empty_audits"] += 1
        msg = None
        if s["empty_audits"] >= self.cfg.empty_audits_before_alert and self._may_alert(s):
            s["alerted_at"] = iso(self.now)
            msg = (f"⚠️ {self.name} returned no postings at all in {s['empty_audits']} audit sweeps in a row. "
                   "That is unusual: it may be blocked, or the scraper may have changed.")
        self._save(s)
        return msg
