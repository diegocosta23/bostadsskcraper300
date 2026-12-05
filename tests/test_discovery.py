"""Local-only source discovery capture tests."""

from __future__ import annotations

from pathlib import Path

import pytest
from alembic import command
from alembic.config import Config
from sqlalchemy import select
from sqlalchemy.orm import Session

from housing_hunter.database.engine import create_database_engine
from housing_hunter.database.models import (
    DiscoveryCandidate,
    Listing,
    Source,
    SourceAccessMethod,
    SourceStatus,
)
from housing_hunter.discovery.repository import DiscoveryRepository
from housing_hunter.sources.registry import SourceRegistry
from housing_hunter.ui.views.discovery_page import build_manual_search_url


def _engine(tmp_path: Path):
    database_path = tmp_path / "discovery.sqlite3"
    config = Config(str(Path(__file__).resolve().parents[1] / "alembic.ini"))
    config.set_main_option("sqlalchemy.url", f"sqlite:///{database_path.as_posix()}")
    config.attributes["database_path"] = database_path
    config.attributes["backup_dir"] = tmp_path / "backups"
    command.upgrade(config, "head")
    return create_database_engine(database_path)


def test_url_and_pasted_text_are_saved_only_as_unapproved_manual_candidate(tmp_path) -> None:
    engine = _engine(tmp_path)
    try:
        repository = DiscoveryRepository(engine)
        candidate = repository.capture(
            title="User-supplied rental lead",
            category="private_landlord",
            classification="landlord",
            confidence=0.6,
            original_url="https://housing.example.test/vacancies?id=7#unit",
            pasted_text="User-pasted content; not fetched by the application.",
        )

        assert candidate.original_url == "https://housing.example.test/vacancies?id=7#unit"
        assert candidate.pasted_text == "User-pasted content; not fetched by the application."
        assert candidate.status == "pending_review"
        assert candidate.source_id is not None
        source = SourceRegistry(engine).get(candidate.source_id)
        assert source is not None
        assert source.access_method == SourceAccessMethod.MANUAL
        assert source.status == SourceStatus.DISCOVERED
        assert source.original_url == candidate.original_url
        assert source.terms_allow_automation is False
        assert SourceRegistry(engine).approved_sources() == []
    finally:
        engine.dispose()


def test_text_only_candidate_does_not_invent_a_source_url(tmp_path) -> None:
    engine = _engine(tmp_path)
    try:
        repository = DiscoveryRepository(engine)
        candidate = repository.capture(
            title="Friend's tip",
            category="other",
            classification="other",
            original_url="",
            pasted_text="A friend shared a possible vacancy. No URL was supplied.",
        )
        assert candidate.source_id is None
        assert candidate.original_url is None
        assert repository.list_recent()[0].id == candidate.id
    finally:
        engine.dispose()


def test_candidate_rejects_non_http_urls_and_empty_input(tmp_path) -> None:
    engine = _engine(tmp_path)
    try:
        repository = DiscoveryRepository(engine)
        with pytest.raises(ValueError, match=r"HTTP\(S\)"):
            repository.capture(
                title="Unsafe source",
                category="marketplace",
                classification="platform",
                original_url="javascript:alert(1)",
                pasted_text="",
            )
        with pytest.raises(ValueError, match="Enter an original URL"):
            repository.capture(
                title="Empty",
                category="other",
                classification="other",
                original_url="",
                pasted_text="",
            )
        assert repository.list_recent() == []
    finally:
        engine.dispose()


def test_manual_web_search_url_is_encoded_and_requires_user_query() -> None:
    from urllib.parse import parse_qs, urlsplit

    query = 'fastighetsägare Solna "lediga lägenheter"'
    url = build_manual_search_url(query)
    parsed = urlsplit(url)
    assert parsed.scheme == "https"
    assert parsed.netloc == "www.google.com"
    assert parse_qs(parsed.query) == {"q": [query]}
    with pytest.raises(ValueError, match="sökord"):
        build_manual_search_url("  ")


def test_deleting_candidate_removes_its_unused_manual_source(tmp_path) -> None:
    engine = _engine(tmp_path)
    try:
        repository = DiscoveryRepository(engine)
        candidate = repository.capture(
            title="Disposable user tip",
            category="marketplace",
            classification="platform",
            original_url="https://example.test/tip",
            pasted_text="Sensitive details pasted by the user.",
        )
        assert repository.delete(candidate.id)
        assert not repository.delete(candidate.id)
        with Session(engine) as session:
            assert (
                session.scalar(
                    select(DiscoveryCandidate).where(DiscoveryCandidate.id == candidate.id)
                )
                is None
            )
            assert session.scalar(select(Source).where(Source.id == candidate.source_id)) is None
    finally:
        engine.dispose()


def test_explicit_import_parses_text_without_verifying_unknown_facts(tmp_path) -> None:
    engine = _engine(tmp_path)
    try:
        repository = DiscoveryRepository(engine)
        candidate = repository.capture(
            title="Synthetic parser fixture",
            category="other",
            classification="other",
            original_url="",
            pasted_text=(
                "DEMO: Solna, 2 rum, 54 m², hyra 10 500 kr/mån, "
                "förstahandskontrakt tillsvidare, ingen kö."
            ),
        )
        listing_id = repository.import_as_listing(candidate.id)
        with Session(engine) as session:
            listing = session.get(Listing, listing_id)
            assert listing is not None
            assert listing.base_rent_sek == 10500
            assert listing.rooms == 2
            assert listing.match_classification == "unverified"
            assert listing.total_cost_verified is False
            assert session.get(DiscoveryCandidate, candidate.id).status == "imported_unverified"
    finally:
        engine.dispose()


def test_deleting_imported_candidate_removes_listing_and_unused_source(tmp_path) -> None:
    engine = _engine(tmp_path)
    try:
        repository = DiscoveryRepository(engine)
        candidate = repository.capture(
            title="DEMO disposable candidate",
            category="other",
            classification="other",
            original_url="",
            pasted_text="DEMO: 2 rum i Solna, hyra 10 000 kr.",
        )
        listing_id = repository.import_as_listing(candidate.id)
        source_id = repository.list_recent()[0].source_id
        assert source_id is not None
        assert repository.delete(candidate.id)
        with Session(engine) as session:
            assert session.get(Listing, listing_id) is None
            assert session.get(Source, source_id) is None
    finally:
        engine.dispose()
