"""Raw snapshot per run (after the personal-data strip), so parsers can be fixed and replayed without re-fetching."""
from __future__ import annotations

import gzip
import json
import shutil
from datetime import datetime, timedelta
from pathlib import Path


def save(root: Path, source: str, run_id: int, kind: str, now: datetime, records: list[dict], meta: dict) -> Path:
    d = root / source / now.strftime("%Y-%m-%d")
    d.mkdir(parents=True, exist_ok=True)
    p = d / f"{run_id:06d}-{kind}.json.gz"
    with gzip.open(p, "wt", encoding="utf-8") as f:
        json.dump({"meta": meta, "records": records}, f, ensure_ascii=False)
    return p


def load(path: Path) -> dict:
    with gzip.open(path, "rt", encoding="utf-8") as f:
        return json.load(f)


def prune(root: Path, now: datetime, days: int = 14) -> int:
    """Delete day folders older than `days`. Returns how many were removed."""
    removed, cutoff = 0, (now - timedelta(days=days)).strftime("%Y-%m-%d")
    if not root.exists():
        return 0
    for src in root.iterdir():
        for day in src.iterdir() if src.is_dir() else []:
            if day.is_dir() and day.name < cutoff:
                shutil.rmtree(day)
                removed += 1
    return removed
