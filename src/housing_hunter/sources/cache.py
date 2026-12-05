"""Bounded in-memory HTTP response cache with validators and TTL handling."""

from __future__ import annotations

import time
from collections import OrderedDict
from collections.abc import Callable, Mapping
from dataclasses import dataclass


@dataclass(frozen=True, slots=True)
class CachedResponse:
    status_code: int
    headers: dict[str, str]
    content: bytes
    stored_at: float
    expires_at: float

    @property
    def validators(self) -> dict[str, str]:
        result: dict[str, str] = {}
        if etag := self.headers.get("etag"):
            result["If-None-Match"] = etag
        if modified := self.headers.get("last-modified"):
            result["If-Modified-Since"] = modified
        return result


class ResponseCache:
    """Small LRU response cache; callers decide source-specific cache eligibility."""

    def __init__(
        self,
        *,
        ttl_seconds: float = 300,
        max_entries: int = 256,
        max_bytes: int = 16_000_000,
        clock: Callable[[], float] = time.monotonic,
    ) -> None:
        if ttl_seconds < 0 or max_entries < 1 or max_bytes < 1:
            raise ValueError("Cache limits must be non-negative and at least one.")
        self.ttl_seconds = ttl_seconds
        self.max_entries = max_entries
        self.max_bytes = max_bytes
        self._clock = clock
        self._entries: OrderedDict[str, CachedResponse] = OrderedDict()

    def peek(self, key: str) -> CachedResponse | None:
        """Return any entry, including a stale validator candidate, and refresh its LRU order."""
        entry = self._entries.get(key)
        if entry is not None:
            self._entries.move_to_end(key)
        return entry

    def get_fresh(self, key: str) -> CachedResponse | None:
        entry = self.peek(key)
        return entry if entry is not None and entry.expires_at > self._clock() else None

    def store(
        self,
        key: str,
        *,
        status_code: int,
        headers: Mapping[str, str],
        content: bytes,
        ttl_seconds: float | None = None,
    ) -> None:
        """Store a response respecting no-store and the configured TTL ceiling."""
        normalized = {name.lower(): value for name, value in headers.items()}
        directives = _cache_control(normalized.get("cache-control", ""))
        if (
            "no-store" in directives
            or "private" in directives
            or normalized.get("vary", "").strip() == "*"
        ):
            self.remove(key)
            return
        ttl = self.ttl_seconds if ttl_seconds is None else min(self.ttl_seconds, ttl_seconds)
        if "no-cache" in directives:
            ttl = 0
        ttl = max(0.0, ttl)
        now = self._clock()
        self._entries[key] = CachedResponse(
            status_code=status_code,
            headers=normalized,
            content=content,
            stored_at=now,
            expires_at=now + ttl,
        )
        self._entries.move_to_end(key)
        while len(self._entries) > self.max_entries or self._total_bytes() > self.max_bytes:
            self._entries.popitem(last=False)

    def refresh(self, key: str, *, headers: Mapping[str, str]) -> CachedResponse | None:
        """Refresh an entry following a 304 response; preserve its representation."""
        previous = self.peek(key)
        if previous is None:
            return None
        merged_headers = dict(previous.headers)
        merged_headers.update({name.lower(): value for name, value in headers.items()})
        self.store(
            key,
            status_code=previous.status_code,
            headers=merged_headers,
            content=previous.content,
            ttl_seconds=cache_ttl(merged_headers, self.ttl_seconds),
        )
        return self.peek(key)

    def remove(self, key: str) -> None:
        self._entries.pop(key, None)

    def _total_bytes(self) -> int:
        return sum(len(entry.content) for entry in self._entries.values())


def _cache_control(value: str) -> dict[str, str | None]:
    directives: dict[str, str | None] = {}
    for item in value.split(","):
        name, separator, argument = item.strip().partition("=")
        if name:
            directives[name.lower()] = argument.strip('"') if separator else None
    return directives


def cache_ttl(headers: Mapping[str, str], default_ttl: float) -> float:
    """Derive a non-negative TTL from max-age, capped by the local default."""
    normalized = {name.lower(): value for name, value in headers.items()}
    directives = _cache_control(normalized.get("cache-control", ""))
    raw_age = directives.get("max-age")
    if raw_age is None:
        return default_ttl
    try:
        return min(default_ttl, max(0.0, float(raw_age)))
    except ValueError:
        return default_ttl
