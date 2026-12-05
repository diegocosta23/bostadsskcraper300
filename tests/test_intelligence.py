"""Synthetic-only tests for local Swedish listing intelligence."""

from __future__ import annotations

from datetime import UTC, datetime, timedelta

from housing_hunter.config.settings import AppSettings
from housing_hunter.database.base import Base
from housing_hunter.database.engine import create_database_engine
from housing_hunter.database.models import Listing
from housing_hunter.intelligence.evaluation import evaluate
from housing_hunter.intelligence.maintenance import mark_stale_unverified
from housing_hunter.intelligence.parsers import parse_swedish_listing


def test_swedish_text_parsers_keep_explicit_evidence() -> None:
    parsed = parse_swedish_listing(
        "Lägenhet i Solna, 2 rum och kök, 54,5 m². Hyra 10 500 kr/mån. "
        "Förstahandskontrakt tillsvidare. Ingen kö krävs."
    )
    assert parsed.rent_sek.value == 10500
    assert parsed.rooms.value == 2
    assert parsed.area_sqm.value == 54.5
    assert parsed.location.value == "Solna"
    assert parsed.contract_type.value == "first_hand"
    assert parsed.duration_type.value == "indefinite"
    assert parsed.queue_requirement.value == "not_required"
    assert parsed.rent_sek.evidence == "10 500 kr/mån"


def test_html_and_ambiguous_values_remain_unknown() -> None:
    parsed = parse_swedish_listing("<h1>Exempel</h1><p>Hyra enligt överenskommelse</p>")
    assert parsed.rent_sek.value is None
    assert parsed.rooms.value is None
    outcome = evaluate(parsed, AppSettings())
    assert outcome.classification == "unverified"
    assert all(c.result.value == "unknown" for c in outcome.criteria)


def test_budget_unknown_without_total_cost_and_score_is_explainable() -> None:
    parsed = parse_swedish_listing("Solna, 2 rum, förstahand, tillsvidare, ingen kö")
    outcome = evaluate(parsed, AppSettings())
    budget = next(item for item in outcome.criteria if item.key == "budget")
    assert budget.result.value == "unknown"
    assert outcome.factor_points["queue_free"] == 25
    assert outcome.factor_points["room_fit"] == 5
    assert "kö inte krävs" in outcome.reasons["queue_free"]


def test_stale_verified_match_becomes_unverified_not_unavailable(tmp_path) -> None:
    engine = create_database_engine(tmp_path / "stale.sqlite3")
    Base.metadata.create_all(engine)
    now = datetime.now(UTC)
    try:
        from sqlalchemy.orm import Session

        with Session(engine) as session, session.begin():
            listing = Listing(
                match_classification="verified",
                match_score=80,
                last_seen_at=now - timedelta(days=8),
            )
            session.add(listing)
            session.flush()
            listing_id = listing.id
        assert mark_stale_unverified(engine, now=now) == 1
        with Session(engine) as session:
            current = session.get(Listing, listing_id)
            assert current is not None
            assert current.match_classification == "unverified"
            assert current.match_score is None
            assert current.status.value == "new"
    finally:
        engine.dispose()
