from __future__ import annotations

from dataclasses import dataclass, field


@dataclass
class RawPosting:
    """What a source returns. Company level only: no recruiter names, emails, phones or descriptions (principle 1)."""

    source: str
    source_job_id: str
    url: str
    title: str
    company: str | None
    location: str | None
    posted_date: str | None  # date-only, informational; "new" is decided by our own first_seen
    raw: dict = field(default_factory=dict)  # the allowlisted record, kept for the snapshot
