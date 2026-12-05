"""Conservative stale classification and possible-duplicate linking."""

from __future__ import annotations

from datetime import UTC, datetime, timedelta

from sqlalchemy import func, select
from sqlalchemy.engine import Engine
from sqlalchemy.orm import Session

from housing_hunter.database.models import Listing, ListingLink, ListingSource


def mark_stale_unverified(
    engine: Engine, *, stale_after_days: int = 7, now: datetime | None = None
) -> int:
    """Downgrade stale verified matches without claiming they are unavailable."""
    if stale_after_days < 1:
        raise ValueError("stale_after_days must be positive")
    cutoff = (now or datetime.now(UTC)) - timedelta(days=stale_after_days)
    with Session(engine) as session, session.begin():
        stale = session.scalars(
            select(Listing).where(
                Listing.match_classification == "verified",
                func.coalesce(Listing.last_seen_at, Listing.first_seen_at) < cutoff,
            )
        ).all()
        for listing in stale:
            listing.match_classification = "unverified"
            listing.match_score = None
        return len(stale)


def suggest_possible_duplicates(engine: Engine) -> int:
    """Link exact URL or strong field matches for human review; never merge listings."""
    with Session(engine) as session, session.begin():
        listings = session.scalars(select(Listing).order_by(Listing.id)).all()
        sources = session.scalars(select(ListingSource)).all()
        urls: dict[str, set[str]] = {}
        for link in sources:
            if link.normalized_url:
                urls.setdefault(link.normalized_url.strip().rstrip("/").casefold(), set()).add(
                    link.listing_id
                )
        proposed: dict[tuple[str, str], tuple[float, str]] = {}
        for ids in urls.values():
            ordered = sorted(ids)
            for idx, left_id in enumerate(ordered):
                for right_id in ordered[idx + 1 :]:
                    proposed[(left_id, right_id)] = (1.0, "Exakt samma normaliserade URL")
        for idx, left_listing in enumerate(listings):
            if (
                not left_listing.address
                or not left_listing.rooms
                or not left_listing.living_area_sqm
            ):
                continue
            for right_listing in listings[idx + 1 :]:
                if (
                    left_listing.address.casefold(),
                    left_listing.rooms,
                    left_listing.living_area_sqm,
                ) == (
                    (right_listing.address or "").casefold(),
                    right_listing.rooms,
                    right_listing.living_area_sqm,
                ):
                    proposed.setdefault(
                        (left_listing.id, right_listing.id), (0.9, "Samma adress, rum och boyta")
                    )
        existing = set(session.scalars(select(ListingLink.pair_key)).all())
        added = 0
        for (left_id, right_id), (confidence, reason) in proposed.items():
            pair_key = f"{left_id}:{right_id}"
            if pair_key in existing:
                continue
            session.add(
                ListingLink(
                    listing_id=left_id,
                    possible_duplicate_id=right_id,
                    pair_key=pair_key,
                    confidence=confidence,
                    reason=reason,
                    status="needs_review",
                )
            )
            added += 1
        return added
