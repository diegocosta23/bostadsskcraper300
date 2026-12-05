"""Source adapter boundary shared by permitted API, feed, and HTML integrations."""

from __future__ import annotations

from typing import Protocol

from housing_hunter.database.models import Source
from housing_hunter.sources.http_client import SourceResponse


class SourceAdapter(Protocol):
    """One source-specific integration that returns a bounded raw response."""

    async def fetch(self, source: Source, url: str) -> SourceResponse:
        """Fetch one source-owned URL after policy checks."""
