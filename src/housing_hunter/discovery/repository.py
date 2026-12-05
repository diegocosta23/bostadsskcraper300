"""Local-only capture and review storage for user-submitted source candidates."""

from __future__ import annotations

from dataclasses import dataclass
from datetime import datetime
from urllib.parse import urlsplit

from sqlalchemy import func, select
from sqlalchemy.engine import Engine
from sqlalchemy.orm import Session

from housing_hunter.config.settings import AppSettings
from housing_hunter.database.models import (
    CriterionEvaluation,
    DiscoveryCandidate,
    Listing,
    ListingObservation,
    ListingSource,
    ListingStatus,
    ScanSourceResult,
    ScoreExplanation,
    Source,
    SourceAccessMethod,
    SourceStatus,
    VerificationHistory,
)
from housing_hunter.intelligence.evaluation import RULESET_VERSION, evaluate
from housing_hunter.intelligence.parsers import parse_swedish_listing

SOURCE_CATEGORIES = (
    "private_landlord",
    "housing_association",
    "marketplace",
    "rental_platform",
    "direct_portal",
    "search_discovery",
    "small_property_company",
    "other",
)
CLASSIFICATIONS = ("landlord", "housing_association", "platform", "other")
MAX_PASTED_TEXT_LENGTH = 64_000


@dataclass(frozen=True, slots=True)
class DiscoveryCandidateRecord:
    """Detached source candidate row safe to pass to the UI."""

    id: str
    source_id: str | None
    title: str | None
    category: str
    classification: str
    confidence: float | None
    original_url: str | None
    pasted_text: str | None
    status: str
    submitted_at: datetime


class DiscoveryRepository:
    """Persist user-submitted candidate URLs/text without making network requests."""

    def __init__(self, engine: Engine) -> None:
        self.engine = engine

    def capture(
        self,
        *,
        title: str,
        category: str,
        classification: str,
        original_url: str,
        pasted_text: str,
        confidence: float | None = None,
    ) -> DiscoveryCandidateRecord:
        """Save a candidate with its original URL and optional user-pasted source text."""
        title_value = title.strip() or None
        url_value = original_url.strip() or None
        if category not in SOURCE_CATEGORIES:
            raise ValueError("Choose a known source category.")
        if classification not in CLASSIFICATIONS:
            raise ValueError("Choose a known source classification.")
        if url_value is None and not pasted_text.strip():
            raise ValueError("Enter an original URL or paste source text.")
        if len(pasted_text) > MAX_PASTED_TEXT_LENGTH:
            raise ValueError(
                f"Pasted source text is limited to {MAX_PASTED_TEXT_LENGTH} characters."
            )
        if confidence is not None and not 0 <= confidence <= 1:
            raise ValueError("Confidence must be between 0.0 and 1.0.")

        source: Source | None = None
        if url_value is not None:
            parsed = urlsplit(url_value)
            if (
                parsed.scheme.lower() not in {"http", "https"}
                or not parsed.hostname
                or parsed.username is not None
                or parsed.password is not None
            ):
                raise ValueError("Original URL must be a public HTTP(S) URL without credentials.")
            try:
                port = parsed.port
            except ValueError as exc:
                raise ValueError("Original URL contains an invalid port.") from exc
            hostname = parsed.hostname
            authority = f"[{hostname}]" if ":" in hostname else hostname
            if port is not None:
                authority += f":{port}"
            base_url = f"{parsed.scheme.lower()}://{authority}"
            source = Source(
                name=title_value or parsed.hostname,
                category=category,
                base_url=base_url,
                original_url=url_value,
                access_method=SourceAccessMethod.MANUAL,
                status=SourceStatus.DISCOVERED,
                confidence=confidence,
                terms_allow_automation=False,
            )

        candidate = DiscoveryCandidate(
            title=title_value,
            category=category,
            classification=classification,
            confidence=confidence,
            original_url=url_value,
            pasted_text=pasted_text if pasted_text.strip() else None,
            status="pending_review",
        )
        with Session(self.engine) as session, session.begin():
            if source is not None:
                session.add(source)
                session.flush()
                candidate.source_id = source.id
            session.add(candidate)
            session.flush()
            record = self._record(candidate)
        return record

    def list_recent(self, *, limit: int = 500) -> list[DiscoveryCandidateRecord]:
        """Return recent source candidates for the discovery review table."""
        if not 1 <= limit <= 2_000:
            raise ValueError("Candidate page size must be 1–2,000.")
        with Session(self.engine) as session:
            rows = session.scalars(
                select(DiscoveryCandidate)
                .order_by(DiscoveryCandidate.submitted_at.desc(), DiscoveryCandidate.id)
                .limit(limit)
            )
            return [self._record(row) for row in rows]

    def delete(self, candidate_id: str) -> bool:
        """Delete pasted text and candidate metadata, plus its unused discovered source."""
        with Session(self.engine) as session, session.begin():
            candidate = session.get(DiscoveryCandidate, candidate_id)
            if candidate is None:
                return False
            source_id = candidate.source_id
            imported_listing_id = candidate.imported_listing_id
            session.delete(candidate)
            if imported_listing_id:
                listing = session.get(Listing, imported_listing_id)
                if listing is not None:
                    session.delete(listing)
            # Apply FK cascades before deciding whether the source is still referenced.
            session.flush()
            if source_id is not None:
                source = session.get(Source, source_id)
                if source is not None and source.status == SourceStatus.DISCOVERED:
                    linked_listings = session.scalar(
                        select(func.count(ListingSource.id)).where(
                            ListingSource.source_id == source_id
                        )
                    )
                    scan_results = session.scalar(
                        select(func.count(ScanSourceResult.id)).where(
                            ScanSourceResult.source_id == source_id
                        )
                    )
                    remaining_candidates = session.scalar(
                        select(func.count(DiscoveryCandidate.id)).where(
                            DiscoveryCandidate.source_id == source_id,
                            DiscoveryCandidate.id != candidate_id,
                        )
                    )
                    if not linked_listings and not scan_results and not remaining_candidates:
                        session.delete(source)
            return True

    def import_as_listing(self, candidate_id: str, settings: AppSettings | None = None) -> str:
        """Explicitly parse locally pasted text into a provenance-linked unverified listing."""
        settings = settings or AppSettings()
        with Session(self.engine) as session, session.begin():
            candidate = session.get(DiscoveryCandidate, candidate_id)
            if candidate is None:
                raise ValueError("Candidate does not exist.")
            if candidate.imported_listing_id:
                raise ValueError("Candidate has already been imported.")
            if not candidate.pasted_text or not candidate.pasted_text.strip():
                raise ValueError("Paste source text before importing this candidate.")
            parsed = parse_swedish_listing(candidate.pasted_text)
            source = session.get(Source, candidate.source_id) if candidate.source_id else None
            if source is None:
                marker = f"manual://candidate/{candidate.id}"
                source = Source(
                    name=candidate.title or "Manuell textinmatning",
                    category=candidate.category,
                    base_url=marker,
                    original_url=candidate.original_url or marker,
                    access_method=SourceAccessMethod.MANUAL,
                    status=SourceStatus.DISCOVERED,
                    terms_allow_automation=False,
                )
                session.add(source)
                session.flush()
                candidate.source_id = source.id
            listing = Listing(
                source_id=source.id,
                base_rent_sek=parsed.rent_sek.value
                if isinstance(parsed.rent_sek.value, int)
                else None,
                total_cost_verified=False,
                rooms=parsed.rooms.value if isinstance(parsed.rooms.value, int) else None,
                living_area_sqm=parsed.area_sqm.value
                if isinstance(parsed.area_sqm.value, float)
                else None,
                area=str(parsed.location.value) if parsed.location.value else None,
                contract_type=str(parsed.contract_type.value)
                if parsed.contract_type.value
                else None,
                duration_type=str(parsed.duration_type.value)
                if parsed.duration_type.value
                else None,
                queue_requirement=str(parsed.queue_requirement.value)
                if parsed.queue_requirement.value
                else None,
                status=ListingStatus.UNVERIFIED,
                match_classification="unverified",
            )
            session.add(listing)
            session.flush()
            original_url = candidate.original_url or f"manual://candidate/{candidate.id}"
            listing_source = ListingSource(
                listing_id=listing.id,
                source_id=source.id,
                original_url=original_url,
                normalized_url=original_url if candidate.original_url else None,
                is_primary=True,
            )
            session.add(listing_source)
            session.flush()
            for key, parsed_value in (
                ("rent_sek", parsed.rent_sek),
                ("rooms", parsed.rooms),
                ("area_sqm", parsed.area_sqm),
                ("location", parsed.location),
                ("contract_type", parsed.contract_type),
                ("duration_type", parsed.duration_type),
                ("queue_requirement", parsed.queue_requirement),
            ):
                if parsed_value.value is not None and parsed_value.evidence:
                    session.add(
                        ListingObservation(
                            listing_source_id=listing_source.id,
                            field_name=key,
                            new_value=str(parsed_value.value),
                            evidence_reference=parsed_value.evidence,
                        )
                    )
                    session.add(
                        VerificationHistory(
                            listing_id=listing.id,
                            field_name=key,
                            result="unknown",
                            evidence_url=original_url,
                            evidence_text=parsed_value.evidence,
                            source_id=source.id,
                            verified_by="local_parser_unverified_source",
                        )
                    )
            outcome = evaluate(parsed, settings)
            listing.match_classification = outcome.classification
            listing.match_score = outcome.score
            for item in outcome.criteria:
                session.add(
                    CriterionEvaluation(
                        listing_id=listing.id,
                        criterion_key=item.key,
                        result=item.result,
                        reason=item.reason,
                        evidence_reference=item.evidence,
                        ruleset_version=RULESET_VERSION,
                    )
                )
            session.add(
                ScoreExplanation(
                    listing_id=listing.id,
                    ruleset_version=RULESET_VERSION,
                    total_points=outcome.score,
                    factor_points=outcome.factor_points,
                    reasons=outcome.reasons,
                )
            )
            candidate.imported_listing_id = listing.id
            candidate.status = "imported_unverified"
            session.flush()
            return listing.id

    @staticmethod
    def _record(candidate: DiscoveryCandidate) -> DiscoveryCandidateRecord:
        return DiscoveryCandidateRecord(
            id=candidate.id,
            source_id=candidate.source_id,
            title=candidate.title,
            category=candidate.category,
            classification=candidate.classification,
            confidence=candidate.confidence,
            original_url=candidate.original_url,
            pasted_text=candidate.pasted_text,
            status=candidate.status,
            submitted_at=candidate.submitted_at,
        )
