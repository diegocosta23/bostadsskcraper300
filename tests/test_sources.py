"""Mock-transport tests for source approvals, robots, limits, retries, and cache."""

from __future__ import annotations

from datetime import UTC, datetime
from pathlib import Path

import httpx
import pytest
from alembic import command
from alembic.config import Config
from bs4 import BeautifulSoup
from sqlalchemy import inspect

from housing_hunter.database.engine import create_database_engine
from housing_hunter.database.models import Source, SourceAccessMethod, SourceStatus
from housing_hunter.sources.errors import (
    AccessDeniedError,
    ResponseTooLargeError,
    RetryExhaustedError,
    RobotsDeniedError,
    SourcePolicyError,
    UnsafeTargetError,
)
from housing_hunter.sources.http_client import SourceHttpClient
from housing_hunter.sources.rate_limit import AsyncRateLimiter
from housing_hunter.sources.registry import SourceRegistry

FIXTURE = Path(__file__).parent / "fixtures" / "source_demo_listing.html"
HTML = FIXTURE.read_bytes()


def _engine(tmp_path: Path):
    database_path = tmp_path / "sources.sqlite3"
    config = Config(str(Path(__file__).resolve().parents[1] / "alembic.ini"))
    config.set_main_option("sqlalchemy.url", f"sqlite:///{database_path.as_posix()}")
    config.attributes["database_path"] = database_path
    config.attributes["backup_dir"] = tmp_path / "backups"
    command.upgrade(config, "head")
    return create_database_engine(database_path)


def _approved_source(**overrides: object) -> Source:
    now = datetime.now(UTC)
    values: dict[str, object] = {
        "id": "source-demo-1",
        "name": "DEMO · mock source",
        "category": "DEMO",
        "base_url": "https://source.test/",
        "original_url": "https://source.test/",
        "access_method": SourceAccessMethod.PERMITTED_HTML,
        "status": SourceStatus.APPROVED,
        "reviewer": "Test reviewer",
        "approved_at": now,
        "terms_checked_at": now,
        "terms_summary": "DEMO test fixture; automation explicitly approved for test.",
        "terms_allow_automation": True,
        "robots_checked_at": now,
        "robots_result": "allowed",
        "min_interval_seconds": 0,
    }
    values.update(overrides)
    return Source(**values)  # type: ignore[arg-type]


def test_source_registry_requires_terms_robots_and_manual_approval(tmp_path) -> None:
    engine = _engine(tmp_path)
    try:
        registry = SourceRegistry(engine)
        candidate = registry.add_candidate(
            name="DEMO · source",
            category="DEMO",
            base_url="https://source.test/",
            original_url="https://source.test/",
            access_method=SourceAccessMethod.PERMITTED_HTML,
            min_interval_seconds=0,
        )
        assert candidate.status == SourceStatus.DISCOVERED
        with pytest.raises(SourcePolicyError, match="terms"):
            registry.approve(candidate.id, reviewer="Reviewer")

        registry.record_terms_review(
            candidate.id, summary="Reviewed fictional test terms.", allows_automation=True
        )
        registry.record_robots_result(candidate.id, result="allowed")
        approved = registry.approve(candidate.id, reviewer="Reviewer")
        assert approved.status == SourceStatus.APPROVED
        assert registry.approved_sources()[0].id == candidate.id

        registry.record_terms_review(
            candidate.id,
            summary="Updated terms no longer allow automation.",
            allows_automation=False,
        )
        assert registry.get(candidate.id).status == SourceStatus.DISCOVERED  # type: ignore[union-attr]
        assert registry.approved_sources() == []

        registry.record_terms_review(
            candidate.id, summary="Reviewed fictional terms", allows_automation=True
        )
        registry.record_robots_result(candidate.id, result="allowed")
        registry.approve(candidate.id, reviewer="Reviewer")
        registry.record_robots_result(candidate.id, result="blocked")
        blocked = registry.get(candidate.id)
        assert blocked is not None and blocked.status == SourceStatus.DISABLED
        assert "terms_allow_automation" in {
            column["name"] for column in inspect(engine).get_columns("sources")
        }
    finally:
        engine.dispose()


@pytest.mark.asyncio
async def test_http_fetch_checks_robots_and_parses_only_demo_html() -> None:
    requests: list[httpx.Request] = []

    def handler(request: httpx.Request) -> httpx.Response:
        requests.append(request)
        if request.url.path == "/robots.txt":
            return httpx.Response(200, text="User-agent: *\nAllow: /\n")
        return httpx.Response(
            200, content=HTML, headers={"content-type": "text/html; charset=utf-8"}
        )

    recorded: list[tuple[str, str]] = []
    client = SourceHttpClient(
        transport=httpx.MockTransport(handler),
        robots_recorder=lambda source_id, result: recorded.append((source_id, result)),
    )
    response = await client.get(_approved_source(), "https://source.test/fixture/1")
    parsed = BeautifulSoup(response.text, "html.parser")

    assert response.status_code == 200
    assert parsed.select_one("article[data-fixture='DEMO']") is not None
    assert [request.url.path for request in requests] == ["/robots.txt", "/fixture/1"]
    assert recorded == [("source-demo-1", "allowed")]


@pytest.mark.asyncio
async def test_manual_unreviewed_or_disallowed_sources_never_make_requests() -> None:
    requests: list[httpx.Request] = []

    def handler(request: httpx.Request) -> httpx.Response:
        requests.append(request)
        return httpx.Response(200)

    client = SourceHttpClient(transport=httpx.MockTransport(handler))
    manual = _approved_source(access_method=SourceAccessMethod.MANUAL)
    with pytest.raises(SourcePolicyError):
        await client.get(manual, "https://source.test/listings")
    unreviewed = _approved_source(terms_allow_automation=False)
    with pytest.raises(SourcePolicyError):
        await client.get(unreviewed, "https://source.test/listings")
    assert requests == []


@pytest.mark.asyncio
async def test_robots_disallow_stops_before_listing_request() -> None:
    requests: list[str] = []

    def handler(request: httpx.Request) -> httpx.Response:
        requests.append(request.url.path)
        return httpx.Response(
            200,
            text=(
                "User-agent: *\nDisallow: /private\nAllow: /\n"
                if request.url.path == "/robots.txt"
                else "not reached"
            ),
        )

    client = SourceHttpClient(transport=httpx.MockTransport(handler))
    with pytest.raises(RobotsDeniedError):
        await client.get(_approved_source(), "https://source.test/private/listings")
    assert requests == ["/robots.txt"]


@pytest.mark.asyncio
async def test_retry_respects_retry_after_and_caches_response() -> None:
    requests: list[httpx.Request] = []
    sleeps: list[float] = []

    async def fake_sleep(delay: float) -> None:
        sleeps.append(delay)

    def handler(request: httpx.Request) -> httpx.Response:
        requests.append(request)
        if request.url.path == "/robots.txt":
            return httpx.Response(404)
        if len([item for item in requests if item.url.path == "/feed.json"]) == 1:
            return httpx.Response(503, headers={"retry-after": "0.25"})
        return httpx.Response(
            200, json={"fixture": "DEMO"}, headers={"cache-control": "max-age=60"}
        )

    client = SourceHttpClient(
        transport=httpx.MockTransport(handler),
        max_attempts=3,
        sleep=fake_sleep,
    )
    source = _approved_source(access_method=SourceAccessMethod.FEED)
    first = await client.get(source, "https://source.test/feed.json")
    second = await client.get(source, "https://source.test/feed.json")

    assert first.status_code == 200
    assert not first.from_cache
    assert second.from_cache
    assert sleeps == [0.25]
    assert len([item for item in requests if item.url.path == "/feed.json"]) == 2


@pytest.mark.asyncio
async def test_stale_cache_revalidates_with_etag() -> None:
    requests: list[httpx.Request] = []

    def handler(request: httpx.Request) -> httpx.Response:
        requests.append(request)
        if request.url.path == "/robots.txt":
            return httpx.Response(404)
        if "If-None-Match" in request.headers:
            return httpx.Response(304, headers={"cache-control": "max-age=30"})
        return httpx.Response(
            200,
            content=HTML,
            headers={"etag": '"demo-v1"', "cache-control": "max-age=0"},
        )

    client = SourceHttpClient(transport=httpx.MockTransport(handler))
    source = _approved_source()
    await client.get(source, "https://source.test/fixture")
    result = await client.get(source, "https://source.test/fixture")

    assert result.revalidated and result.from_cache
    assert result.content == HTML
    assert any("If-None-Match" in request.headers for request in requests)


@pytest.mark.asyncio
async def test_authentication_antibot_and_cross_origin_redirect_are_never_bypassed() -> None:
    requests: list[str] = []

    def denied_handler(request: httpx.Request) -> httpx.Response:
        requests.append(request.url.path)
        return httpx.Response(404) if request.url.path == "/robots.txt" else httpx.Response(403)

    denied_client = SourceHttpClient(transport=httpx.MockTransport(denied_handler))
    with pytest.raises(AccessDeniedError):
        await denied_client.get(_approved_source(), "https://source.test/listings")
    assert requests == ["/robots.txt", "/listings"]

    def redirect_handler(request: httpx.Request) -> httpx.Response:
        if request.url.path == "/robots.txt":
            return httpx.Response(404)
        return httpx.Response(302, headers={"location": "https://other.test/collect"})

    redirect_client = SourceHttpClient(transport=httpx.MockTransport(redirect_handler))
    with pytest.raises(UnsafeTargetError):
        await redirect_client.get(_approved_source(), "https://source.test/redirect")


@pytest.mark.asyncio
async def test_body_challenge_and_response_size_limit_stop_fetch() -> None:
    def challenge_handler(request: httpx.Request) -> httpx.Response:
        if request.url.path == "/robots.txt":
            return httpx.Response(404)
        return httpx.Response(200, text="Please verify you are human")

    client = SourceHttpClient(transport=httpx.MockTransport(challenge_handler))
    with pytest.raises(AccessDeniedError):
        await client.get(_approved_source(), "https://source.test/challenge")

    def large_handler(request: httpx.Request) -> httpx.Response:
        if request.url.path == "/robots.txt":
            return httpx.Response(404)
        return httpx.Response(200, content=b"x" * 100)

    limited = SourceHttpClient(transport=httpx.MockTransport(large_handler), max_response_bytes=20)
    with pytest.raises(ResponseTooLargeError):
        await limited.get(_approved_source(), "https://source.test/large")


@pytest.mark.asyncio
async def test_live_robots_block_disables_approved_source_in_registry(tmp_path) -> None:
    engine = _engine(tmp_path)
    try:
        registry = SourceRegistry(engine)
        candidate = registry.add_candidate(
            name="DEMO · source",
            category="DEMO",
            base_url="https://source.test/",
            original_url="https://source.test/",
            access_method=SourceAccessMethod.PERMITTED_HTML,
            min_interval_seconds=0,
        )
        registry.record_terms_review(
            candidate.id, summary="Reviewed fictional terms", allows_automation=True
        )
        registry.record_robots_result(candidate.id, result="allowed")
        source = registry.approve(candidate.id, reviewer="Reviewer")

        def handler(_request: httpx.Request) -> httpx.Response:
            return httpx.Response(200, text="User-agent: *\nDisallow: /\n")

        client = SourceHttpClient.with_registry(engine, transport=httpx.MockTransport(handler))
        with pytest.raises(RobotsDeniedError):
            await client.get(source, "https://source.test/listings")
        saved = registry.get(candidate.id)
        assert saved is not None and saved.status == SourceStatus.DISABLED
    finally:
        engine.dispose()


@pytest.mark.asyncio
async def test_timeout_is_retried_with_bounded_exponential_backoff() -> None:
    requests: list[str] = []
    sleeps: list[float] = []

    async def fake_sleep(delay: float) -> None:
        sleeps.append(delay)

    def handler(request: httpx.Request) -> httpx.Response:
        requests.append(request.url.path)
        if request.url.path == "/robots.txt":
            return httpx.Response(404)
        raise httpx.ReadTimeout("DEMO simulated timeout", request=request)

    client = SourceHttpClient(
        transport=httpx.MockTransport(handler),
        max_attempts=2,
        backoff_seconds=0.1,
        sleep=fake_sleep,
    )
    with pytest.raises(RetryExhaustedError, match="bounded attempts"):
        await client.get(_approved_source(), "https://source.test/slow")
    assert requests == ["/robots.txt", "/slow", "/slow"]
    assert sleeps == [0.1]


@pytest.mark.asyncio
async def test_rate_limiter_enforces_interval_per_source() -> None:
    current_time = [0.0]
    delays: list[float] = []

    async def fake_sleep(delay: float) -> None:
        delays.append(delay)
        current_time[0] += delay

    limiter = AsyncRateLimiter(clock=lambda: current_time[0], sleep=fake_sleep)
    await limiter.wait("source-a", 0.4)
    await limiter.wait("source-a", 0.4)
    await limiter.wait("source-b", 0.4)
    assert delays == [0.4]
