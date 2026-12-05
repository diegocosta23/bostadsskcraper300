"""Application draft persistence and exact recipient/content approval gate."""

from __future__ import annotations

import hashlib
import hmac
import json
from dataclasses import dataclass
from datetime import UTC, datetime

from sqlalchemy import select
from sqlalchemy.engine import Engine
from sqlalchemy.orm import Session

from housing_hunter.applications.crypto import protect
from housing_hunter.database.models import Application, ApplicationStatus, Listing, ListingStatus


@dataclass(frozen=True, slots=True)
class ApplicationRow:
    id: str
    listing_id: str
    status: ApplicationStatus
    draft_text: str
    recipient: str | None
    approved_at: datetime | None
    follow_up_at: datetime | None


def build_swedish_draft(listing: Listing) -> str:
    """Draft an inquiry from stored listing facts without inventing applicant facts."""
    rent = (
        f"{listing.total_cost_sek:,} kr/mån".replace(",", " ")
        if listing.total_cost_verified and listing.total_cost_sek
        else "månadskostnad enligt annonsen"
    )
    details = [
        value
        for value in (
            listing.area,
            f"{listing.rooms} rum" if listing.rooms else None,
            rent,
        )
        if value
    ]
    return (
        "Hej,\n\nJag är intresserad av bostaden"
        + (" (" + ", ".join(details) + ")" if details else "")
        + ". Är den fortfarande tillgänglig?\n\n"
        "Berätta gärna hur ansökningsprocessen ser ut.\n\n"
        "Vänliga hälsningar,\n[Ditt namn]"
    )


def _approval_digest(recipient: str, message: str) -> str:
    return hashlib.sha256(recipient.encode("utf-8") + b"\x00" + message.encode("utf-8")).hexdigest()


class ApplicationRepository:
    def __init__(self, engine: Engine) -> None:
        self.engine = engine

    def create_draft(
        self,
        listing_id: str,
        *,
        applicant_profile: dict[str, str] | None = None,
        follow_up_at: datetime | None = None,
    ) -> str:
        with Session(self.engine) as session, session.begin():
            listing = session.get(Listing, listing_id)
            if listing is None:
                raise ValueError("Annonsen finns inte.")
            listing.status = ListingStatus.APPLICATION_PREPARED
            profile_ciphertext = None
            if applicant_profile:
                serialized = json.dumps(
                    applicant_profile, ensure_ascii=False, sort_keys=True
                ).encode("utf-8")
                profile_ciphertext = protect(serialized)
            row = Application(
                listing_id=listing_id,
                status=ApplicationStatus.DRAFT,
                procedure_snapshot={"procedure": listing.application_procedure},
                requirements_snapshot={
                    "employment": listing.employment_requirement,
                    "income": listing.income_requirement,
                    "credit": listing.credit_requirement,
                },
                draft_text=build_swedish_draft(listing),
                applicant_profile_ciphertext=profile_ciphertext,
                follow_up_at=follow_up_at,
            )
            session.add(row)
            session.flush()
            return row.id

    def list_recent(self) -> list[ApplicationRow]:
        with Session(self.engine) as session:
            rows = session.scalars(
                select(Application).order_by(Application.updated_at.desc())
            ).all()
            return [
                ApplicationRow(
                    row.id,
                    row.listing_id,
                    row.status,
                    row.draft_text or "",
                    row.approved_recipient,
                    row.approved_at,
                    row.follow_up_at,
                )
                for row in rows
            ]

    def available_listings(self) -> list[tuple[str, str]]:
        with Session(self.engine) as session:
            rows = session.scalars(select(Listing).order_by(Listing.created_at.desc())).all()
            return [
                (row.id, " — ".join(part for part in (row.address, row.area) if part) or row.id)
                for row in rows
            ]

    def delete(self, application_id: str) -> bool:
        with Session(self.engine) as session, session.begin():
            row = session.get(Application, application_id)
            if row is None:
                return False
            listing_id = row.listing_id
            session.delete(row)
            session.flush()
            listing = session.get(Listing, listing_id)
            active_draft = session.scalar(
                select(Application.id).where(
                    Application.listing_id == listing_id,
                    Application.status.in_(
                        (
                            ApplicationStatus.DRAFT,
                            ApplicationStatus.REVIEW,
                            ApplicationStatus.APPROVED,
                        )
                    ),
                )
            )
            if (
                listing is not None
                and not active_draft
                and listing.status == ListingStatus.APPLICATION_PREPARED
            ):
                listing.status = (
                    ListingStatus.ACTIVE
                    if listing.match_classification == "verified"
                    else ListingStatus.UNVERIFIED
                )
            return True

    def update_draft(
        self,
        application_id: str,
        *,
        recipient: str,
        message: str,
        follow_up_at: datetime | None = None,
    ) -> bool:
        if not recipient.strip() or not message.strip():
            raise ValueError("Mottagare och meddelandetext måste fyllas i.")
        with Session(self.engine) as session, session.begin():
            row = session.get(Application, application_id)
            if row is None:
                return False
            if row.status == ApplicationStatus.SUBMITTED:
                raise ValueError("En inskickad ansökan kan inte redigeras som utkast.")
            row.approved_recipient = None
            row.approved_message_sha256 = None
            row.approved_at = None
            row.status = ApplicationStatus.REVIEW
            row.draft_text = message
            row.follow_up_at = follow_up_at
            row.procedure_snapshot = {
                **(row.procedure_snapshot or {}),
                "review_recipient": recipient,
            }
            return True

    def approve_exact_content(
        self, application_id: str, *, recipient: str, message: str, explicitly_confirmed: bool
    ) -> bool:
        if not explicitly_confirmed:
            raise ValueError("Explicit confirmation is required.")
        if not recipient.strip() or not message.strip():
            raise ValueError("Mottagare och meddelandetext måste fyllas i.")
        with Session(self.engine) as session, session.begin():
            row = session.get(Application, application_id)
            if row is None:
                return False
            if row.status == ApplicationStatus.SUBMITTED:
                raise ValueError("En inskickad ansökan kan inte godkännas på nytt.")
            if row.draft_text != message:
                raise ValueError("Texten skiljer sig från sparat utkast.")
            row.approved_recipient = recipient
            row.approved_message_sha256 = _approval_digest(recipient, message)
            row.approved_at = datetime.now(UTC)
            row.status = ApplicationStatus.APPROVED
            row.procedure_snapshot = {
                **(row.procedure_snapshot or {}),
                "review_recipient": recipient,
            }
            return True

    def update_follow_up(self, application_id: str, *, follow_up_at: datetime | None) -> bool:
        """Change only the reminder date while preserving submitted and approval state."""
        with Session(self.engine) as session, session.begin():
            row = session.get(Application, application_id)
            if row is None:
                return False
            if row.status != ApplicationStatus.SUBMITTED:
                raise ValueError("Uppföljningsdatum kan ändras här efter att ansökan skickats.")
            row.follow_up_at = follow_up_at
            return True

    def is_exactly_approved(self, application_id: str, *, recipient: str, message: str) -> bool:
        with Session(self.engine) as session:
            row = session.get(Application, application_id)
            if row is None or row.approved_at is None or row.approved_recipient != recipient:
                return False
            expected = _approval_digest(recipient, message)
            return bool(
                row.status == ApplicationStatus.APPROVED
                and row.draft_text == message
                and row.approved_message_sha256
                and hmac.compare_digest(row.approved_message_sha256, expected)
            )

    def mark_submitted(
        self,
        application_id: str,
        *,
        recipient: str,
        message: str,
        follow_up_at: datetime | None = None,
    ) -> bool:
        """Record an externally sent application only when exact approval still matches."""
        with Session(self.engine) as session, session.begin():
            row = session.get(Application, application_id)
            if row is None:
                return False
            if (
                row.status != ApplicationStatus.APPROVED
                or row.approved_recipient != recipient
                or row.draft_text != message
                or row.approved_message_sha256 is None
                or not hmac.compare_digest(
                    row.approved_message_sha256, _approval_digest(recipient, message)
                )
            ):
                raise ValueError(
                    "Submission is blocked until exact recipient and message are approved."
                )
            row.status = ApplicationStatus.SUBMITTED
            row.submitted_at = datetime.now(UTC)
            row.follow_up_at = follow_up_at
            listing = session.get(Listing, row.listing_id)
            if listing is not None:
                listing.status = ListingStatus.APPLIED
            return True
