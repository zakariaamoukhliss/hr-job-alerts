"""Configuration: YAML files in config/, secrets from the environment only (never from the repository)."""
from __future__ import annotations

import os
from pathlib import Path
from types import SimpleNamespace

import yaml


def ns(obj):
    """dict -> attribute access, recursively. Lists of dicts stay lists of namespaces."""
    if isinstance(obj, dict):
        return SimpleNamespace(**{k: ns(v) for k, v in obj.items()})
    if isinstance(obj, list):
        return [ns(v) for v in obj]
    return obj


def load_dotenv(path: str | Path = ".env") -> None:
    """Tiny .env loader for local runs. Existing environment variables win; Railway sets real variables."""
    p = Path(path)
    if not p.exists():
        return
    for line in p.read_text(encoding="utf-8").splitlines():
        line = line.strip()
        if not line or line.startswith("#") or "=" not in line:
            continue
        k, v = line.split("=", 1)
        os.environ.setdefault(k.strip(), v.strip().strip('"').strip("'"))


def _merge(base: dict, over: dict | None) -> dict:
    """`over` laid on top of `base`, recursively for dicts; any other value (lists included) replaces."""
    out = dict(base)
    for k, v in (over or {}).items():
        out[k] = _merge(base[k], v) if isinstance(v, dict) and isinstance(base.get(k), dict) else v
    return out


class Settings:
    def __init__(self, config_dir: Path, data_dir: Path):
        self.config_dir, self.data_dir = Path(config_dir), Path(data_dir)
        raw = {n: yaml.safe_load((self.config_dir / f"{n}.yaml").read_text(encoding="utf-8")) for n in
               ("search", "sources", "schedule", "notify")}
        self.raw = raw
        self.search, self.sources, self.schedule, self.notify = (ns(raw[n]) for n in ("search", "sources", "schedule", "notify"))
        self._schedules: dict[str, object] = {}

    def schedule_for(self, source: str):
        """schedule.yaml with that source's `per_source` overrides merged on top. A source with no entry gets the defaults."""
        if source not in self._schedules:
            sched = self.raw["schedule"]
            base = {k: v for k, v in sched.items() if k != "per_source"}
            self._schedules[source] = ns(_merge(base, (sched.get("per_source") or {}).get(source)))
        return self._schedules[source]

    def queries_for(self, source: str) -> list:
        """The source's own queries from search.yaml `source_queries`, else the shared `queries`."""
        own = (self.raw["search"].get("source_queries") or {}).get(source)
        return ns(own) if own else self.search.queries

    def source_enabled(self, source: str) -> bool:
        cfg = self.raw["sources"].get(source)
        return bool(cfg) and bool(cfg.get("enabled", True))

    @property
    def db_path(self) -> Path:
        return self.data_dir / "hr_job_alerts.db"

    @property
    def lock_path(self) -> Path:
        return self.data_dir / ".lock"

    @property
    def snapshot_dir(self) -> Path:
        return self.data_dir / "snapshots"


def load_settings(config_dir: str | Path | None = None, data_dir: str | Path | None = None) -> Settings:
    config_dir = Path(config_dir or os.environ.get("HRJA_CONFIG_DIR") or "config")
    data_dir = Path(data_dir or os.environ.get("HRJA_DATA_DIR") or "data")
    data_dir.mkdir(parents=True, exist_ok=True)
    return Settings(config_dir, data_dir)


def secret(name: str) -> str | None:
    """Secrets come from the environment only. Never log or print the returned value."""
    v = os.environ.get(name)
    return v.strip() if v and v.strip() else None
