"""Policy-gated HTTP transport for approved source APIs, feeds, and HTML."""

from __future__ import annotations

import asyncio
import logging
import time
from collections.abc import Awaitable, Callable, Mapping
from dataclasses import dataclass
from datetime import UTC, datetime
from email.utils import parsedate_to_datetime
from urllib.parse import urljoin
from urllib.robotparser import RobotFileParser

import httpx
from sqlalchemy.engine import Engine

from housing_hunter.database.models import Source
from housing_hunter.sources.cache import CachedResponse, ResponseCache, cache_ttl
from housing_hunter.sources.errors import (
    AccessDeniedError,
    ResponseTooLargeError,
    RetryExhaustedError,
    RobotsDeniedError,
    UnsafeTargetError,
)
from housing_hunter.sources.policy import (
    HTTP_ACCESS_METHODS,
    assert_source_eligible,
    assert_target_in_source,
    validate_source_origin,
)
from housing_hunter.sources.rate_limit import AsyncRateLimiter

logger = logging.getLogger(__name__)
RobotsRecorder = Callable[[str, str], None]
Sleep = Callable[[float], Awaitable[None]]


@dataclass(frozen=True, slots=True)
class SourceResponse:
    """Bounded HTTP response body and cache/provenance metadata."""

    url: str
    status_code: int
    headers: Mapping[str, str]
    content: bytes
    fetched_at: datetime
    from_cache: bool = False
    revalidated: bool = False

    @property
    def text(self) -> str:
        """Decode the response using its declared encoding, falling back to UTF-8."""
        encoding = "utf-8"
        content_type = self.headers.get("content-type", "")
        for item in content_type.split(";")[1:]:
            name, separator, value = item.strip().partition("=")
            if separator and name.lower() == "charset":
                encoding = value.strip('"')
                break
        try:
            return self.content.decode(encoding)
        except (LookupError, UnicodeDecodeError):
            return self.content.decode("utf-8", errors="replace")


class SourceHttpClient:
    """HTTP GET client that enforces source approval, robots, rate, and response bounds."""

    def __init__(
        self,
        *,
        transport: httpx.AsyncBaseTransport | None = None,
        timeout_seconds: float = 15.0,
        max_attempts: int = 3,
        backoff_seconds: float = 0.5,
        max_backoff_seconds: float = 8.0,
        max_retry_after_seconds: float = 30.0,
        max_response_bytes: int = 2_000_000,
        user_agent: str = "HousingHunter/0.1 (permitted source client)",
        cache: ResponseCache | None = None,
        rate_limiter: AsyncRateLimiter | None = None,
        robots_ttl_seconds: float = 86_400,
        robots_recorder: RobotsRecorder | None = None,
        sleep: Sleep = asyncio.sleep,
        clock: Callable[[], float] = time.monotonic,
    ) -> None:
        if timeout_seconds <= 0 or max_attempts < 1 or max_response_bytes < 1:
            raise ValueError("Timeout, attempts, and response size must be positive.")
        self.transport = transport
        self.timeout_seconds = timeout_seconds
        self.max_attempts = max_attempts
        self.backoff_seconds = max(0.0, backoff_seconds)
        self.max_backoff_seconds = max(0.0, max_backoff_seconds)
        self.max_retry_after_seconds = max(0.0, max_retry_after_seconds)
        self.max_response_bytes = max_response_bytes
        self.user_agent = user_agent
        self.cache = cache or ResponseCache(clock=clock)
        self.rate_limiter = rate_limiter or AsyncRateLimiter(clock=clock, sleep=sleep)
        self.robots_ttl_seconds = robots_ttl_seconds
        self.robots_recorder = robots_recorder
        self.sleep = sleep
        self.clock = clock
        self._robots: dict[str, tuple[RobotFileParser | None, str, float, int | None]] = {}
        self._robots_locks: dict[tuple[int, str], asyncio.Lock] = {}
        self._crawl_delays: dict[str, int] = {}

    @classmethod
    def with_registry(cls, engine: Engine, **kwargs: object) -> SourceHttpClient:
        """Create a client that persists each live robots outcome to the registry DB."""
        from housing_hunter.sources.registry import SourceRegistry

        registry = SourceRegistry(engine)
        return cls(robots_recorder=registry.record_live_robots_check, **kwargs)  # type: ignore[arg-type]

    async def get(self, source: Source, url: str) -> SourceResponse:
        """Fetch one source-owned URL; manual, denied, and unreviewed sources fail closed."""
        assert_source_eligible(source, allowed_methods=HTTP_ACCESS_METHODS)
        assert_target_in_source(source, url)
        await self._ensure_robots_allowed(source, url)

        cache_key = f"{source.id}:{url}"
        cached = self.cache.get_fresh(cache_key)
        if cached is not None:
            return _as_response(url, cached, from_cache=True)
        stale = self.cache.peek(cache_key)
        request_headers = {
            "User-Agent": self.user_agent,
            "Accept": "text/html,application/json,*/*",
        }
        if stale is not None:
            request_headers.update(stale.validators)

        response = await self._request_with_retries(source, url, request_headers)
        if response.status_code == 304:
            refreshed = self.cache.refresh(cache_key, headers=response.headers)
            if refreshed is None:
                raise RetryExhaustedError("Source returned 304 without a cached representation.")
            return _as_response(url, refreshed, from_cache=True, revalidated=True)
        if response.status_code in {401, 403} or _looks_like_challenge(response):
            raise AccessDeniedError(
                f"Source {source.id} returned an authentication or anti-bot block; access stopped."
            )
        if response.status_code == 429:
            raise RetryExhaustedError(
                f"Source {source.id} remained rate limited after bounded retries."
            )
        if response.status_code >= 500:
            raise RetryExhaustedError(
                f"Source {source.id} returned HTTP {response.status_code} after bounded retries."
            )

        self.cache.store(
            cache_key,
            status_code=response.status_code,
            headers=response.headers,
            content=response.content,
            ttl_seconds=cache_ttl(response.headers, self.cache.ttl_seconds),
        )
        return response

    async def fetch(self, source: Source, url: str) -> SourceResponse:
        """Satisfy the source adapter protocol using the guarded HTTP GET path."""
        return await self.get(source, url)

    async def _ensure_robots_allowed(self, source: Source, target_url: str) -> None:
        scheme, host, port = validate_source_origin(source)
        origin = f"{scheme}://{host}" + (f":{port}" if port is not None else "")
        cached = self._robots.get(origin)
        if cached is not None and cached[2] > self.clock():
            robots_parser, result, _expires, crawl_delay = cached
            self._assert_robots_target(source, robots_parser, result, target_url, crawl_delay)
            return

        lock_key = (id(asyncio.get_running_loop()), origin)
        lock = self._robots_locks.setdefault(lock_key, asyncio.Lock())
        async with lock:
            cached = self._robots.get(origin)
            if cached is not None and cached[2] > self.clock():
                robots_parser, result, _expires, crawl_delay = cached
                self._assert_robots_target(source, robots_parser, result, target_url, crawl_delay)
                return
            robots_url = f"{origin}/robots.txt"
            try:
                response = await self._request_with_retries(
                    source,
                    robots_url,
                    {"User-Agent": self.user_agent, "Accept": "text/plain"},
                    apply_rate_limit=False,
                )
            except Exception as exc:
                self._record_robots(source.id, "unavailable")
                raise RobotsDeniedError(
                    "Could not verify robots.txt; automated fetch is blocked."
                ) from exc

            parser: RobotFileParser | None
            if response.status_code == 404:
                parser, result, crawl_delay = None, "no_robots_file", None
            elif response.status_code in {401, 403}:
                parser, result, crawl_delay = None, "blocked", None
            elif response.status_code >= 400:
                parser, result, crawl_delay = None, "unavailable", None
            else:
                if _looks_like_challenge(response):
                    parser, result, crawl_delay = None, "blocked", None
                else:
                    parser = RobotFileParser(robots_url)
                    parser.parse(response.text.splitlines())
                    result = (
                        "allowed" if parser.can_fetch(self.user_agent, target_url) else "blocked"
                    )
                    parsed_delay = parser.crawl_delay(self.user_agent)
                    crawl_delay = int(parsed_delay) if parsed_delay is not None else None
            self._robots[origin] = (
                parser,
                result,
                self.clock() + self.robots_ttl_seconds,
                crawl_delay,
            )
            self._record_robots(source.id, result)
            self._assert_robots_target(source, parser, result, target_url, crawl_delay)

    def _assert_robots_target(
        self,
        source: Source,
        parser: RobotFileParser | None,
        result: str,
        target_url: str,
        crawl_delay: int | None,
    ) -> None:
        if result not in {"allowed", "no_robots_file"}:
            raise RobotsDeniedError("robots.txt blocks this source or could not be verified.")
        if parser is not None and not parser.can_fetch(self.user_agent, target_url):
            self._record_robots(source.id, "blocked")
            raise RobotsDeniedError("robots.txt disallows the requested path.")
        self._crawl_delays[source.id] = max(0, crawl_delay or 0)

    def _record_robots(self, source_id: str, result: str) -> None:
        if self.robots_recorder is not None:
            try:
                self.robots_recorder(source_id, result)
            except Exception:
                logger.exception("Could not persist live robots review for source %s", source_id)

    async def _request_with_retries(
        self,
        source: Source,
        url: str,
        headers: Mapping[str, str],
        *,
        apply_rate_limit: bool = True,
    ) -> SourceResponse:
        last_error: Exception | None = None
        for attempt in range(self.max_attempts):
            if apply_rate_limit:
                await self.rate_limiter.wait(
                    source.id,
                    max(source.min_interval_seconds, self._crawl_delays.get(source.id, 0)),
                )
            try:
                response = await self._single_request(source, url, headers)
            except (httpx.TimeoutException, httpx.TransportError) as exc:
                last_error = exc
                if attempt + 1 < self.max_attempts:
                    await self.sleep(self._retry_delay(attempt, None))
                    continue
                break

            if response.status_code in {429, 500, 502, 503, 504}:
                last_error = RetryExhaustedError(f"HTTP {response.status_code}")
                if attempt + 1 < self.max_attempts:
                    await self.sleep(
                        self._retry_delay(attempt, response.headers.get("retry-after"))
                    )
                    continue
            return response

        raise RetryExhaustedError(
            f"Could not retrieve {url} after {self.max_attempts} bounded attempts."
        ) from last_error

    async def _single_request(
        self, source: Source, url: str, headers: Mapping[str, str]
    ) -> SourceResponse:
        request_url = url
        timeout = httpx.Timeout(self.timeout_seconds)
        async with httpx.AsyncClient(
            transport=self.transport,
            timeout=timeout,
            follow_redirects=False,
            trust_env=False,
        ) as client:
            for _redirect_number in range(6):
                assert_target_in_source(source, request_url)
                request = client.build_request("GET", request_url, headers=headers)
                response = await client.send(request, stream=True)
                if response.status_code in {301, 302, 303, 307, 308}:
                    location = response.headers.get("location")
                    await response.aclose()
                    if not location:
                        raise UnsafeTargetError("Source redirect omitted its target URL.")
                    request_url = urljoin(request_url, location)
                    assert_target_in_source(source, request_url)
                    continue
                body = bytearray()
                async for chunk in response.aiter_bytes():
                    body.extend(chunk)
                    if len(body) > self.max_response_bytes:
                        await response.aclose()
                        raise ResponseTooLargeError(
                            f"Source response exceeded {self.max_response_bytes} bytes."
                        )
                result = SourceResponse(
                    url=str(response.url),
                    status_code=response.status_code,
                    headers=dict(response.headers),
                    content=bytes(body),
                    fetched_at=datetime.now(UTC),
                )
                await response.aclose()
                return result
        raise UnsafeTargetError("Source exceeded the allowed number of same-origin redirects.")

    def _retry_delay(self, attempt: int, retry_after: str | None) -> float:
        if retry_after:
            try:
                return min(self.max_retry_after_seconds, max(0.0, float(retry_after)))
            except ValueError:
                try:
                    retry_time = parsedate_to_datetime(retry_after)
                    if retry_time.tzinfo is None:
                        retry_time = retry_time.replace(tzinfo=UTC)
                    seconds = float((retry_time - datetime.now(UTC)).total_seconds())
                    return min(self.max_retry_after_seconds, max(0.0, seconds))
                except (TypeError, ValueError, OverflowError):
                    pass
        return float(min(self.max_backoff_seconds, self.backoff_seconds * (2**attempt)))


def _as_response(
    url: str,
    cached: CachedResponse,
    *,
    from_cache: bool,
    revalidated: bool = False,
) -> SourceResponse:
    return SourceResponse(
        url=url,
        status_code=cached.status_code,
        headers=cached.headers,
        content=cached.content,
        fetched_at=datetime.now(UTC),
        from_cache=from_cache,
        revalidated=revalidated,
    )


def _looks_like_challenge(response: SourceResponse) -> bool:
    snippet = response.content[:64_000].decode("utf-8", errors="ignore").casefold()
    signals = (
        "verify you are human",
        "checking your browser",
        "cf-chl-",
        "captcha challenge",
        "enable javascript and cookies to continue",
    )
    return any(signal in snippet for signal in signals)
