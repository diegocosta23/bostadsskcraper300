"""Persistent source registry and explicit policy-review workflow."""

from __future__ import annotations

from datetime import UTC, datetime

from sqlalchemy import select, update
from sqlalchemy.engine import Engine
from sqlalchemy.orm import Session

from housing_hunter.database.models import Source, SourceAccessMethod, SourceStatus
from housing_hunter.sources.errors import SourcePolicyError
from housing_hunter.sources.policy import (
    ALLOWED_ROBOTS_RESULTS,
    AUTOMATED_ACCESS_METHODS,
    assert_source_eligible,
)


class SourceRegistry:
    """Store source candidates and require current policy review before approval."""

    def __init__(self, engine: Engine) -> None:
        self.engine = engine

    def list_sources(self) -> list[Source]:
        """Return sources ordered by current status and name."""
        with Session(self.engine) as session:
            return list(session.scalars(select(Source).order_by(Source.status, Source.name)))

    def get(self, source_id: str) -> Source | None:
        """Return one detached registry record."""
        with Session(self.engine) as session:
            source = session.get(Source, source_id)
            if source is not None:
                session.expunge(source)
            return source

    def add_candidate(
        self,
        *,
        name: str,
        category: str,
        base_url: str,
        original_url: str,
        access_method: SourceAccessMethod = SourceAccessMethod.MANUAL,
        min_interval_seconds: int = 10_800,
    ) -> Source:
        """Add a disabled-by-policy discovery candidate without approving it."""
        if not name.strip() or not category.strip():
            raise ValueError("Source name and category are required.")
        if min_interval_seconds < 0:
            raise ValueError("Minimum request interval cannot be negative.")
        source = Source(
            name=name.strip(),
            category=category.strip(),
            base_url=base_url.strip(),
            original_url=original_url.strip(),
            access_method=access_method,
            status=SourceStatus.DISCOVERED,
            min_interval_seconds=min_interval_seconds,
            terms_allow_automation=False,
        )
        with Session(self.engine) as session, session.begin():
            session.add(source)
            session.flush()
            session.expunge(source)
        return source

    def record_terms_review(
        self,
        source_id: str,
        *,
        summary: str,
        allows_automation: bool,
        checked_at: datetime | None = None,
    ) -> None:
        """Record a dated terms decision and revoke any older approval."""
        if not summary.strip():
            raise ValueError("A concise source terms summary is required.")
        self._update_review(
            source_id,
            terms_checked_at=checked_at or datetime.now(UTC),
            terms_summary=summary.strip(),
            terms_allow_automation=allows_automation,
        )

    def record_access_method(self, source_id: str, access_method: SourceAccessMethod) -> None:
        """Set a reviewed candidate's planned access method and revoke old approval."""
        self._update_review(source_id, access_method=access_method)

    def record_robots_result(
        self,
        source_id: str,
        *,
        result: str,
        checked_at: datetime | None = None,
    ) -> None:
        """Record a robots check; blocks and unknown outcomes disable the source."""
        normalized = result.strip().lower()
        if normalized not in {"allowed", "blocked", "no_robots_file", "unavailable"}:
            raise ValueError(
                "Robots result must be allowed, blocked, no_robots_file, or unavailable."
            )
        fields: dict[str, object] = {
            "robots_checked_at": checked_at or datetime.now(UTC),
            "robots_result": normalized,
        }
        if normalized not in ALLOWED_ROBOTS_RESULTS:
            fields.update(status=SourceStatus.DISABLED, approved_at=None, reviewer=None)
        self._update_review(source_id, **fields)

    def approve(self, source_id: str, *, reviewer: str) -> Source:
        """Explicitly approve a reviewed source for an allowed automated method."""
        reviewer = reviewer.strip()
        if not reviewer:
            raise ValueError("A reviewer name is required for approval.")
        source = self.get(source_id)
        if source is None:
            raise KeyError(source_id)
        if source.access_method not in AUTOMATED_ACCESS_METHODS:
            raise SourcePolicyError(
                "Manual and forbidden sources cannot be approved for automation."
            )
        if not source.terms_allow_automation or source.terms_checked_at is None:
            raise SourcePolicyError(
                "Source terms must explicitly permit automation before approval."
            )
        if not (source.terms_summary or "").strip():
            raise SourcePolicyError("A source terms summary is required before approval.")
        if source.robots_checked_at is None or source.robots_result not in ALLOWED_ROBOTS_RESULTS:
            raise SourcePolicyError(
                "A current, permissive robots result is required before approval."
            )
        now = datetime.now(UTC)
        with Session(self.engine) as session, session.begin():
            if session.scalar(select(Source.id).where(Source.id == source_id)) is None:
                raise KeyError(source_id)
            session.execute(
                update(Source)
                .where(Source.id == source_id)
                .values(status=SourceStatus.APPROVED, reviewer=reviewer, approved_at=now)
            )
        approved = self.get(source_id)
        assert approved is not None
        assert_source_eligible(approved)
        return approved

    def disable(self, source_id: str) -> bool:
        """Disable a source and clear the previous approval marker."""
        with Session(self.engine) as session, session.begin():
            if session.scalar(select(Source.id).where(Source.id == source_id)) is None:
                return False
            session.execute(
                update(Source)
                .where(Source.id == source_id)
                .values(status=SourceStatus.DISABLED, reviewer=None, approved_at=None)
            )
            return True

    def approved_sources(self) -> list[Source]:
        """Return only explicitly approved sources with recognized automation methods."""
        with Session(self.engine) as session:
            sources = list(
                session.scalars(
                    select(Source)
                    .where(
                        Source.status == SourceStatus.APPROVED,
                        Source.access_method.in_(AUTOMATED_ACCESS_METHODS),
                        Source.reviewer.is_not(None),
                        Source.approved_at.is_not(None),
                        Source.terms_checked_at.is_not(None),
                        Source.terms_summary.is_not(None),
                        Source.terms_summary != "",
                        Source.terms_allow_automation.is_(True),
                        Source.robots_checked_at.is_not(None),
                        Source.robots_result.in_(ALLOWED_ROBOTS_RESULTS),
                    )
                    .order_by(Source.name)
                )
            )
            for source in sources:
                session.expunge(source)
            return sources

    def _update_review(self, source_id: str, **fields: object) -> None:
        fields.setdefault("status", SourceStatus.DISCOVERED)
        fields.setdefault("approved_at", None)
        fields.setdefault("reviewer", None)
        with Session(self.engine) as session, session.begin():
            if session.scalar(select(Source.id).where(Source.id == source_id)) is None:
                raise KeyError(source_id)
            session.execute(update(Source).where(Source.id == source_id).values(**fields))

    def record_live_robots_check(self, source_id: str, result: str) -> None:
        """Persist a runtime robots result without retaining any fetched page content."""
        normalized = result.strip().lower()
        if normalized not in {"allowed", "blocked", "no_robots_file", "unavailable"}:
            raise ValueError("Invalid live robots result.")
        values: dict[str, object] = {
            "robots_result": normalized,
            "robots_checked_at": datetime.now(UTC),
        }
        if normalized not in ALLOWED_ROBOTS_RESULTS:
            values.update(status=SourceStatus.DISABLED, approved_at=None, reviewer=None)
        with Session(self.engine) as session, session.begin():
            if session.scalar(select(Source.id).where(Source.id == source_id)) is None:
                raise KeyError(source_id)
            session.execute(update(Source).where(Source.id == source_id).values(**values))
