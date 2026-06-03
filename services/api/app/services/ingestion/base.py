from __future__ import annotations

from typing import Any, Protocol

from app.services.ingestion.schemas import NormalizedJob


class JobFeedClient(Protocol):
    source_name: str

    def fetch_jobs(self, config: dict[str, Any]) -> list[NormalizedJob]:
        """Fetch and normalize jobs from a public ATS/feed endpoint."""
        ...
