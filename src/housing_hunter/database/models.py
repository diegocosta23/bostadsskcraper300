"""Persistent SQLAlchemy entities for listings, sources, and housing workflows."""

from __future__ import annotations

from datetime import UTC, date, datetime
from enum import StrEnum
from typing import Any
from uuid import uuid4

from sqlalchemy import (
    JSON,
    Boolean,
    Date,
    DateTime,
    Enum,
    Float,
    ForeignKey,
    Index,
    Integer,
    String,
    Text,
    UniqueConstraint,
)
from sqlalchemy.orm import Mapped, mapped_column

from housing_hunter.database.base import Base


def _id() -> str:
    return str(uuid4())


def _utc_now() -> datetime:
    return datetime.now(UTC)


class SourceStatus(StrEnum):
    DISCOVERED = "discovered"
    APPROVED = "approved"
    DISABLED = "disabled"


class SourceAccessMethod(StrEnum):
    OFFICIAL_API = "official_api"
    FEED = "feed"
    EMAIL_ALERT = "email_alert"
    PERMITTED_HTML = "permitted_html"
    MANUAL = "manual"
    FORBIDDEN = "forbidden"


class ListingStatus(StrEnum):
    NEW = "new"
    ACTIVE = "active"
    UNVERIFIED = "unverified"
    CONTACT_REQUIRED = "contact_required"
    APPLICATION_PREPARED = "application_prepared"
    APPLIED = "applied"
    NO_LONGER_AVAILABLE = "no_longer_available"
    REJECTED = "rejected"
    ARCHIVED = "archived"


class EvaluationResult(StrEnum):
    PASS = "pass"
    FAIL = "fail"
    UNKNOWN = "unknown"


class ApplicationStatus(StrEnum):
    DRAFT = "draft"
    REVIEW = "review"
    APPROVED = "approved"
    SUBMITTED = "submitted"
    WITHDRAWN = "withdrawn"


def _enum_values(enum_members: Any) -> list[str]:
    """Persist stable lowercase enum values rather than Python member names."""
    return [member.value for member in enum_members]


class TimestampMixin:
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=_utc_now)
    updated_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), default=_utc_now, onupdate=_utc_now
    )


class Source(TimestampMixin, Base):
    __tablename__ = "sources"
    __table_args__ = (Index("ix_sources_status_category", "status", "category"),)

    id: Mapped[str] = mapped_column(String(36), primary_key=True, default=_id)
    name: Mapped[str] = mapped_column(String(250), nullable=False)
    category: Mapped[str] = mapped_column(String(80), nullable=False)
    base_url: Mapped[str] = mapped_column(String(2048), nullable=False)
    access_method: Mapped[SourceAccessMethod] = mapped_column(
        Enum(
            SourceAccessMethod,
            values_callable=_enum_values,
            native_enum=False,
            length=32,
        ),
        default=SourceAccessMethod.MANUAL,
    )
    robots_checked_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True))
    robots_result: Mapped[str | None] = mapped_column(String(80))
    terms_checked_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True))
    terms_summary: Mapped[str | None] = mapped_column(Text)
    terms_allow_automation: Mapped[bool] = mapped_column(
        Boolean, default=False, server_default="0", nullable=False
    )
    min_interval_seconds: Mapped[int] = mapped_column(Integer, default=10_800)
    status: Mapped[SourceStatus] = mapped_column(
        Enum(
            SourceStatus,
            values_callable=_enum_values,
            native_enum=False,
            length=16,
        ),
        default=SourceStatus.DISCOVERED,
    )
    confidence: Mapped[float | None] = mapped_column(Float)
    original_url: Mapped[str] = mapped_column(String(2048), nullable=False)
    reviewer: Mapped[str | None] = mapped_column(String(250))
    approved_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True))


class DiscoveryCandidate(Base):
    """User-submitted source discovery item, pending review and never auto-fetched."""

    __tablename__ = "discovery_candidates"
    __table_args__ = (Index("ix_discovery_candidates_submitted", "submitted_at"),)

    id: Mapped[str] = mapped_column(String(36), primary_key=True, default=_id)
    source_id: Mapped[str | None] = mapped_column(ForeignKey("sources.id", ondelete="SET NULL"))
    title: Mapped[str | None] = mapped_column(String(250))
    category: Mapped[str] = mapped_column(String(80), nullable=False)
    classification: Mapped[str] = mapped_column(String(40), nullable=False)
    confidence: Mapped[float | None] = mapped_column(Float)
    original_url: Mapped[str | None] = mapped_column(String(2048))
    pasted_text: Mapped[str | None] = mapped_column(Text)
    status: Mapped[str] = mapped_column(String(40), default="pending_review")
    submitted_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=_utc_now)
    imported_listing_id: Mapped[str | None] = mapped_column(
        ForeignKey("listings.id", ondelete="SET NULL")
    )


class Landlord(TimestampMixin, Base):
    __tablename__ = "landlords"
    __table_args__ = (Index("ix_landlords_name", "name"),)

    id: Mapped[str] = mapped_column(String(36), primary_key=True, default=_id)
    name: Mapped[str] = mapped_column(String(250), nullable=False)
    organization_number: Mapped[str | None] = mapped_column(String(32))
    website: Mapped[str | None] = mapped_column(String(2048))
    business_email: Mapped[str | None] = mapped_column(String(320))
    business_phone: Mapped[str | None] = mapped_column(String(64))
    contact_source_url: Mapped[str | None] = mapped_column(String(2048))
    notes: Mapped[str | None] = mapped_column(Text)


class Listing(TimestampMixin, Base):
    __tablename__ = "listings"
    __table_args__ = (
        Index("ix_listings_status_area", "status", "area"),
        Index("ix_listings_match_classification", "match_classification"),
        Index("ix_listings_rent", "base_rent_sek"),
        Index("ix_listings_last_verified", "last_verified_at"),
        Index("ix_listings_publication", "publication_date"),
        Index("ix_listings_rooms", "rooms"),
        Index("ix_listings_landlord", "landlord_id"),
    )

    id: Mapped[str] = mapped_column(String(36), primary_key=True, default=_id)
    source_id: Mapped[str | None] = mapped_column(ForeignKey("sources.id", ondelete="SET NULL"))
    landlord_id: Mapped[str | None] = mapped_column(ForeignKey("landlords.id", ondelete="SET NULL"))
    address: Mapped[str | None] = mapped_column(String(500))
    area: Mapped[str | None] = mapped_column(String(120))
    base_rent_sek: Mapped[int | None] = mapped_column(Integer)
    mandatory_charges_sek: Mapped[int | None] = mapped_column(Integer)
    total_cost_sek: Mapped[int | None] = mapped_column(Integer)
    total_cost_verified: Mapped[bool] = mapped_column(Boolean, default=False)
    rooms: Mapped[int | None] = mapped_column(Integer)
    living_area_sqm: Mapped[float | None] = mapped_column(Float)
    contract_type: Mapped[str | None] = mapped_column(String(80))
    duration_type: Mapped[str | None] = mapped_column(String(80))
    allocation_method: Mapped[str | None] = mapped_column(String(80))
    availability_date: Mapped[date | None] = mapped_column(Date)
    publication_date: Mapped[date | None] = mapped_column(Date)
    phone: Mapped[str | None] = mapped_column(String(64))
    organizational_email: Mapped[str | None] = mapped_column(String(320))
    queue_requirement: Mapped[str | None] = mapped_column(Text)
    application_procedure: Mapped[str | None] = mapped_column(Text)
    employment_requirement: Mapped[str | None] = mapped_column(Text)
    income_requirement: Mapped[str | None] = mapped_column(Text)
    credit_requirement: Mapped[str | None] = mapped_column(Text)
    status: Mapped[ListingStatus] = mapped_column(
        Enum(
            ListingStatus,
            values_callable=_enum_values,
            native_enum=False,
            length=32,
        ),
        default=ListingStatus.NEW,
    )
    last_verified_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True))
    first_seen_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=_utc_now)
    last_seen_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True))
    is_favorite: Mapped[bool] = mapped_column(Boolean, default=False)
    match_classification: Mapped[str] = mapped_column(
        String(16), default="unverified", server_default="unverified", nullable=False
    )
    match_score: Mapped[int | None] = mapped_column(Integer)


class ListingSource(Base):
    __tablename__ = "listing_sources"
    __table_args__ = (
        UniqueConstraint("source_id", "normalized_url", name="uq_listing_source_url"),
        Index("ix_listing_sources_listing", "listing_id"),
        Index("ix_listing_sources_observed", "observed_at"),
    )

    id: Mapped[str] = mapped_column(String(36), primary_key=True, default=_id)
    listing_id: Mapped[str] = mapped_column(ForeignKey("listings.id", ondelete="CASCADE"))
    source_id: Mapped[str] = mapped_column(ForeignKey("sources.id", ondelete="RESTRICT"))
    source_record_id: Mapped[str | None] = mapped_column(String(250))
    original_url: Mapped[str] = mapped_column(String(2048), nullable=False)
    normalized_url: Mapped[str | None] = mapped_column(String(2048))
    raw_payload_reference: Mapped[str | None] = mapped_column(String(2048))
    observed_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=_utc_now)
    is_primary: Mapped[bool] = mapped_column(Boolean, default=False)


class ListingLink(Base):
    """Possible-duplicate relation; records are linked but never merged."""

    __tablename__ = "listing_links"
    __table_args__ = (
        UniqueConstraint("pair_key", name="uq_listing_links_pair"),
        Index("ix_listing_links_review", "status", "confidence"),
    )

    id: Mapped[str] = mapped_column(String(36), primary_key=True, default=_id)
    listing_id: Mapped[str] = mapped_column(ForeignKey("listings.id", ondelete="CASCADE"))
    possible_duplicate_id: Mapped[str] = mapped_column(
        ForeignKey("listings.id", ondelete="CASCADE")
    )
    pair_key: Mapped[str] = mapped_column(String(73), nullable=False)
    confidence: Mapped[float] = mapped_column(Float, nullable=False)
    reason: Mapped[str] = mapped_column(Text, nullable=False)
    status: Mapped[str] = mapped_column(String(32), default="needs_review", nullable=False)
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=_utc_now)


class ListingObservation(Base):
    __tablename__ = "listing_observations"
    __table_args__ = (
        Index("ix_listing_observations_source_time", "listing_source_id", "observed_at"),
    )

    id: Mapped[str] = mapped_column(String(36), primary_key=True, default=_id)
    listing_source_id: Mapped[str] = mapped_column(
        ForeignKey("listing_sources.id", ondelete="CASCADE")
    )
    observed_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=_utc_now)
    field_name: Mapped[str] = mapped_column(String(100), nullable=False)
    old_value: Mapped[str | None] = mapped_column(Text)
    new_value: Mapped[str | None] = mapped_column(Text)
    evidence_reference: Mapped[str | None] = mapped_column(String(2048))


class VerificationHistory(Base):
    __tablename__ = "verification_history"
    __table_args__ = (
        Index("ix_verification_listing_field_time", "listing_id", "field_name", "verified_at"),
    )

    id: Mapped[str] = mapped_column(String(36), primary_key=True, default=_id)
    listing_id: Mapped[str] = mapped_column(ForeignKey("listings.id", ondelete="CASCADE"))
    field_name: Mapped[str] = mapped_column(String(100), nullable=False)
    result: Mapped[EvaluationResult] = mapped_column(
        Enum(EvaluationResult, values_callable=_enum_values, native_enum=False, length=16)
    )
    evidence_url: Mapped[str | None] = mapped_column(String(2048))
    evidence_text: Mapped[str | None] = mapped_column(Text)
    source_id: Mapped[str | None] = mapped_column(ForeignKey("sources.id", ondelete="SET NULL"))
    verified_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=_utc_now)
    verified_by: Mapped[str] = mapped_column(String(80), default="system")


class CriterionEvaluation(Base):
    __tablename__ = "criterion_evaluations"
    __table_args__ = (
        Index("ix_criterion_listing_ruleset", "listing_id", "ruleset_version", "criterion_key"),
    )

    id: Mapped[str] = mapped_column(String(36), primary_key=True, default=_id)
    listing_id: Mapped[str] = mapped_column(ForeignKey("listings.id", ondelete="CASCADE"))
    criterion_key: Mapped[str] = mapped_column(String(100), nullable=False)
    result: Mapped[EvaluationResult] = mapped_column(
        Enum(EvaluationResult, values_callable=_enum_values, native_enum=False, length=16)
    )
    reason: Mapped[str] = mapped_column(Text, nullable=False)
    evidence_reference: Mapped[str | None] = mapped_column(String(2048))
    evaluated_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=_utc_now)
    ruleset_version: Mapped[str] = mapped_column(String(80), nullable=False)


class ScoreExplanation(Base):
    __tablename__ = "score_explanations"
    __table_args__ = (Index("ix_score_explanations_listing_time", "listing_id", "calculated_at"),)

    id: Mapped[str] = mapped_column(String(36), primary_key=True, default=_id)
    listing_id: Mapped[str] = mapped_column(ForeignKey("listings.id", ondelete="CASCADE"))
    ruleset_version: Mapped[str] = mapped_column(String(80), nullable=False)
    total_points: Mapped[int] = mapped_column(Integer, nullable=False)
    factor_points: Mapped[dict[str, Any]] = mapped_column(JSON, nullable=False)
    reasons: Mapped[dict[str, Any]] = mapped_column(JSON, nullable=False)
    calculated_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=_utc_now)


class Contact(TimestampMixin, Base):
    __tablename__ = "contacts"
    __table_args__ = (Index("ix_contacts_follow_up", "follow_up_at"),)

    id: Mapped[str] = mapped_column(String(36), primary_key=True, default=_id)
    name: Mapped[str] = mapped_column(String(250), nullable=False)
    organization: Mapped[str | None] = mapped_column(String(250))
    relationship_category: Mapped[str] = mapped_column(String(80), nullable=False)
    business_contact_json: Mapped[dict[str, Any] | None] = mapped_column(JSON)
    personal_contact_encrypted: Mapped[str | None] = mapped_column(Text)
    contact_source: Mapped[str | None] = mapped_column(String(2048))
    website: Mapped[str | None] = mapped_column(String(2048))
    notes: Mapped[str | None] = mapped_column(Text)
    last_contact_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True))
    follow_up_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True))
    relationship_status: Mapped[str] = mapped_column(String(80), default="new")


class OffMarketOpportunity(TimestampMixin, Base):
    __tablename__ = "off_market_opportunities"
    __table_args__ = (Index("ix_off_market_location", "location"),)

    id: Mapped[str] = mapped_column(String(36), primary_key=True, default=_id)
    source_contact_id: Mapped[str | None] = mapped_column(
        ForeignKey("contacts.id", ondelete="SET NULL")
    )
    expected_availability: Mapped[date | None] = mapped_column(Date)
    location: Mapped[str | None] = mapped_column(String(250))
    estimated_rent_sek: Mapped[int | None] = mapped_column(Integer)
    rooms: Mapped[int | None] = mapped_column(Integer)
    contract_type: Mapped[str | None] = mapped_column(String(80))
    verification_status: Mapped[str] = mapped_column(String(80), default="unverified")
    evidence_notes: Mapped[str | None] = mapped_column(Text)


class Referral(TimestampMixin, Base):
    __tablename__ = "referrals"
    __table_args__ = (Index("ix_referrals_status", "status"),)

    id: Mapped[str] = mapped_column(String(36), primary_key=True, default=_id)
    contact_id: Mapped[str | None] = mapped_column(ForeignKey("contacts.id", ondelete="SET NULL"))
    listing_id: Mapped[str | None] = mapped_column(ForeignKey("listings.id", ondelete="SET NULL"))
    off_market_opportunity_id: Mapped[str | None] = mapped_column(
        ForeignKey("off_market_opportunities.id", ondelete="SET NULL")
    )
    tip_received_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=_utc_now)
    status: Mapped[str] = mapped_column(String(80), default="new")
    produced_opportunity: Mapped[bool] = mapped_column(Boolean, default=False)
    notes: Mapped[str | None] = mapped_column(Text)


class ReferralEvent(Base):
    __tablename__ = "referral_events"
    __table_args__ = (Index("ix_referral_events_referral_time", "referral_id", "occurred_at"),)

    id: Mapped[str] = mapped_column(String(36), primary_key=True, default=_id)
    referral_id: Mapped[str] = mapped_column(ForeignKey("referrals.id", ondelete="CASCADE"))
    occurred_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=_utc_now)
    event_type: Mapped[str] = mapped_column(String(80), nullable=False)
    notes: Mapped[str | None] = mapped_column(Text)
    next_follow_up_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True))


class Application(TimestampMixin, Base):
    __tablename__ = "applications"
    __table_args__ = (
        Index("ix_applications_listing_status", "listing_id", "status"),
        Index("ix_applications_follow_up", "follow_up_at"),
    )

    id: Mapped[str] = mapped_column(String(36), primary_key=True, default=_id)
    listing_id: Mapped[str] = mapped_column(ForeignKey("listings.id", ondelete="CASCADE"))
    status: Mapped[ApplicationStatus] = mapped_column(
        Enum(
            ApplicationStatus,
            values_callable=_enum_values,
            native_enum=False,
            length=16,
        ),
        default=ApplicationStatus.DRAFT,
    )
    procedure_snapshot: Mapped[dict[str, Any] | None] = mapped_column(JSON)
    requirements_snapshot: Mapped[dict[str, Any] | None] = mapped_column(JSON)
    draft_text: Mapped[str | None] = mapped_column(Text)
    applicant_profile_ciphertext: Mapped[str | None] = mapped_column(Text)
    approved_recipient: Mapped[str | None] = mapped_column(String(320))
    approved_message_sha256: Mapped[str | None] = mapped_column(String(64))
    approved_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True))
    submitted_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True))
    follow_up_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True))


class SearchHistory(Base):
    __tablename__ = "search_history"
    __table_args__ = (Index("ix_search_history_started", "started_at"),)

    id: Mapped[str] = mapped_column(String(36), primary_key=True, default=_id)
    query: Mapped[str] = mapped_column(Text, nullable=False)
    filters: Mapped[dict[str, Any]] = mapped_column(JSON, nullable=False)
    started_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=_utc_now)
    finished_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True))
    result_count: Mapped[int] = mapped_column(Integer, default=0)
    source_ids: Mapped[list[str]] = mapped_column(JSON, default=list)


class ScanRun(Base):
    __tablename__ = "scan_runs"
    __table_args__ = (Index("ix_scan_runs_started", "started_at"),)

    id: Mapped[str] = mapped_column(String(36), primary_key=True, default=_id)
    started_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=_utc_now)
    finished_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True))
    status: Mapped[str] = mapped_column(String(40), default="running")
    trigger: Mapped[str] = mapped_column(String(40), default="manual")
    sources_checked: Mapped[int] = mapped_column(Integer, default=0)
    ads_found: Mapped[int] = mapped_column(Integer, default=0)
    verified_count: Mapped[int] = mapped_column(Integer, default=0)
    unverified_count: Mapped[int] = mapped_column(Integer, default=0)
    excluded_count: Mapped[int] = mapped_column(Integer, default=0)
    duplicate_links: Mapped[int] = mapped_column(Integer, default=0)
    failures: Mapped[int] = mapped_column(Integer, default=0)
    duration_ms: Mapped[int | None] = mapped_column(Integer)


class ScanSourceResult(Base):
    __tablename__ = "scan_source_results"
    __table_args__ = (UniqueConstraint("scan_run_id", "source_id", name="uq_scan_source_run"),)

    id: Mapped[str] = mapped_column(String(36), primary_key=True, default=_id)
    scan_run_id: Mapped[str] = mapped_column(ForeignKey("scan_runs.id", ondelete="CASCADE"))
    source_id: Mapped[str] = mapped_column(ForeignKey("sources.id", ondelete="RESTRICT"))
    status: Mapped[str] = mapped_column(String(40), nullable=False)
    started_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True))
    finished_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True))
    response_ms: Mapped[int | None] = mapped_column(Integer)
    items_found: Mapped[int] = mapped_column(Integer, default=0)
    items_failed: Mapped[int] = mapped_column(Integer, default=0)
    error_code: Mapped[str | None] = mapped_column(String(80))
    error_summary: Mapped[str | None] = mapped_column(Text)


class EventLog(Base):
    __tablename__ = "event_log"
    __table_args__ = (Index("ix_event_log_time_level", "occurred_at", "level"),)

    id: Mapped[str] = mapped_column(String(36), primary_key=True, default=_id)
    occurred_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=_utc_now)
    level: Mapped[str] = mapped_column(String(16), nullable=False)
    event_type: Mapped[str] = mapped_column(String(100), nullable=False)
    scan_run_id: Mapped[str | None] = mapped_column(ForeignKey("scan_runs.id", ondelete="SET NULL"))
    source_id: Mapped[str | None] = mapped_column(ForeignKey("sources.id", ondelete="SET NULL"))
    message: Mapped[str] = mapped_column(Text, nullable=False)
    context: Mapped[dict[str, Any]] = mapped_column(JSON, default=dict)


class Notification(Base):
    __tablename__ = "notifications"
    __table_args__ = (UniqueConstraint("dedupe_key", name="uq_notifications_dedupe_key"),)

    id: Mapped[str] = mapped_column(String(36), primary_key=True, default=_id)
    notification_type: Mapped[str] = mapped_column(String(80), nullable=False)
    object_type: Mapped[str] = mapped_column(String(80), nullable=False)
    object_id: Mapped[str] = mapped_column(String(36), nullable=False)
    dedupe_key: Mapped[str] = mapped_column(String(250), nullable=False)
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=_utc_now)
    read_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True))
    settings_snapshot: Mapped[dict[str, Any] | None] = mapped_column(JSON)


class AppSetting(Base):
    __tablename__ = "settings"

    key: Mapped[str] = mapped_column(String(120), primary_key=True)
    value_json: Mapped[dict[str, Any]] = mapped_column(JSON, nullable=False)
    updated_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=_utc_now)
    schema_version: Mapped[int] = mapped_column(Integer, default=1)
