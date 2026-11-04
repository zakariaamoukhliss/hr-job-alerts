from __future__ import annotations

from abc import ABC, abstractmethod
from dataclasses import dataclass

from ..models import RawPosting


class SourceError(RuntimeError):
    """A source failed in a way the run must report loudly. `partial` carries any postings fetched before the failure,
    so a failing query never silently drops the results of the others."""

    def __init__(self, message: str, partial: list[RawPosting] | None = None, partial_raw: list[dict] | None = None):
        super().__init__(message)
        self.partial = partial or []
        self.partial_raw = partial_raw or []


@dataclass
class Query:
    name: str
    keywords: str | None


@dataclass
class FetchPlan:
    queries: list[Query]
    window_s: int
    pages: int


class Source(ABC):
    name: str

    def __init__(self):
        self.last_raw: list[dict] = []   # allowlisted records of the last fetch(), for the snapshot
        self.last_runs: list[dict] = []  # per-call stats (status, items, cost) of the last fetch()

    @abstractmethod
    def fetch(self, plan: FetchPlan) -> list[RawPosting]:
        """Hit the network, fill self.last_raw, return parsed postings. Raise SourceError on failure."""

    @classmethod
    @abstractmethod
    def parse(cls, records: list[dict]) -> list[RawPosting]:
        """Pure function: allowlisted records (a snapshot) -> postings. Used for replay and tests."""
