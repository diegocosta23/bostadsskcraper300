"""SQLite-backed contacts, referrals, and off-market opportunity management."""

from __future__ import annotations

from dataclasses import dataclass
from datetime import UTC, date, datetime

from sqlalchemy import select
from sqlalchemy.engine import Engine
from sqlalchemy.orm import Session

from housing_hunter.config.settings import AppSettings
from housing_hunter.database.models import (
    Contact,
    OffMarketOpportunity,
    Referral,
    ReferralEvent,
)
from housing_hunter.notifications.service import record_notification


@dataclass(frozen=True, slots=True)
class ContactRow:
    id: str
    name: str
    organization: str | None
    relationship_category: str
    business_email: str | None
    business_phone: str | None
    follow_up_at: datetime | None
    notes: str | None


@dataclass(frozen=True, slots=True)
class OpportunityRow:
    id: str
    location: str | None
    expected_availability: date | None
    estimated_rent_sek: int | None
    rooms: int | None
    contract_type: str | None
    verification_status: str
    evidence_notes: str | None


@dataclass(frozen=True, slots=True)
class ReferralRow:
    id: str
    status: str
    tip_received_at: datetime
    contact_id: str | None
    listing_id: str | None
    off_market_opportunity_id: str | None
    notes: str | None


class NetworkRepository:
    """CRUD boundary for local network data and privacy deletion."""

    def __init__(self, engine: Engine, settings: AppSettings | None = None) -> None:
        self.engine = engine
        self.notification_preferences = (settings or AppSettings()).notification_preferences

    def contacts(self) -> list[ContactRow]:
        with Session(self.engine) as session:
            rows = session.scalars(select(Contact).order_by(Contact.name)).all()
            return [
                ContactRow(
                    row.id,
                    row.name,
                    row.organization,
                    row.relationship_category,
                    (row.business_contact_json or {}).get("email"),
                    (row.business_contact_json or {}).get("phone"),
                    row.follow_up_at,
                    row.notes,
                )
                for row in rows
            ]

    def create_contact(
        self,
        *,
        name: str,
        organization: str = "",
        category: str = "landlord",
        email: str = "",
        phone: str = "",
        website: str = "",
        source: str = "",
        notes: str = "",
        follow_up_at: datetime | None = None,
    ) -> str:
        name = name.strip()
        if not name:
            raise ValueError("Ange ett namn.")
        business = {
            key: value.strip()
            for key, value in {"email": email, "phone": phone}.items()
            if value.strip()
        }
        with Session(self.engine) as session, session.begin():
            row = Contact(
                name=name,
                organization=organization.strip() or None,
                relationship_category=category,
                business_contact_json=business or None,
                website=website.strip() or None,
                contact_source=source.strip() or None,
                notes=notes.strip() or None,
                follow_up_at=follow_up_at,
            )
            session.add(row)
            session.flush()
            record_notification(
                session,
                preferences=self.notification_preferences,
                preference_key="off_market",
                notification_type="possible_off_market",
                object_type="opportunity",
                object_id=row.id,
                dedupe_key=f"off-market-tip:{row.id}",
            )
            return row.id

    def delete_contact(self, contact_id: str) -> bool:
        """Erase the contact and its referral notes/events; linked opportunities are unlinked."""
        with Session(self.engine) as session, session.begin():
            row = session.get(Contact, contact_id)
            if row is None:
                return False
            referrals = session.scalars(
                select(Referral).where(Referral.contact_id == contact_id)
            ).all()
            for referral in referrals:
                session.query(ReferralEvent).filter(
                    ReferralEvent.referral_id == referral.id
                ).delete()
                session.delete(referral)
            session.delete(row)
            return True

    def update_contact(self, contact_id: str, **changes: object) -> bool:
        allowed = {
            "name",
            "organization",
            "relationship_category",
            "website",
            "contact_source",
            "notes",
            "follow_up_at",
            "business_email",
            "business_phone",
        }
        if set(changes) - allowed:
            raise ValueError("Unsupported contact field.")
        if "name" in changes and (
            not isinstance(changes["name"], str) or not changes["name"].strip()
        ):
            raise ValueError("Ange ett namn.")
        with Session(self.engine) as session, session.begin():
            row = session.get(Contact, contact_id)
            if row is None:
                return False
            business = dict(row.business_contact_json or {})
            for key, value in changes.items():
                normalized = value.strip() if isinstance(value, str) else value
                if key == "business_email":
                    business["email"] = normalized
                elif key == "business_phone":
                    business["phone"] = normalized
                else:
                    setattr(row, key, normalized)
            row.business_contact_json = {k: v for k, v in business.items() if v} or None
            return True

    def opportunities(self) -> list[OpportunityRow]:
        with Session(self.engine) as session:
            rows = session.scalars(
                select(OffMarketOpportunity).order_by(OffMarketOpportunity.created_at.desc())
            ).all()
            return [
                OpportunityRow(
                    row.id,
                    row.location,
                    row.expected_availability,
                    row.estimated_rent_sek,
                    row.rooms,
                    row.contract_type,
                    row.verification_status,
                    row.evidence_notes,
                )
                for row in rows
            ]

    def create_opportunity(
        self,
        *,
        location: str = "",
        expected_availability: date | None = None,
        estimated_rent_sek: int | None = None,
        rooms: int | None = None,
        contract_type: str = "",
        contact_id: str | None = None,
        evidence_notes: str = "",
    ) -> str:
        if estimated_rent_sek is not None and estimated_rent_sek <= 0:
            raise ValueError("Hyra måste vara positiv.")
        if rooms is not None and rooms < 1:
            raise ValueError("Antal rum måste vara positivt.")
        with Session(self.engine) as session, session.begin():
            row = OffMarketOpportunity(
                location=location.strip() or None,
                expected_availability=expected_availability,
                estimated_rent_sek=estimated_rent_sek,
                rooms=rooms,
                contract_type=contract_type.strip() or None,
                source_contact_id=contact_id,
                evidence_notes=evidence_notes.strip() or None,
                verification_status="unverified",
            )
            session.add(row)
            session.flush()
            record_notification(
                session,
                preferences=self.notification_preferences,
                preference_key="referrals",
                notification_type="relevant_referral",
                object_type="referral",
                object_id=row.id,
                dedupe_key=f"referral:{row.id}",
            )
            return row.id

    def delete_opportunity(self, opportunity_id: str) -> bool:
        with Session(self.engine) as session, session.begin():
            row = session.get(OffMarketOpportunity, opportunity_id)
            if row is None:
                return False
            session.delete(row)
            return True

    def update_opportunity(self, opportunity_id: str, **changes: object) -> bool:
        allowed = {
            "location",
            "expected_availability",
            "estimated_rent_sek",
            "rooms",
            "contract_type",
            "evidence_notes",
            "verification_status",
        }
        if set(changes) - allowed:
            raise ValueError("Unsupported opportunity field.")
        with Session(self.engine) as session, session.begin():
            row = session.get(OffMarketOpportunity, opportunity_id)
            if row is None:
                return False
            for key, value in changes.items():
                setattr(row, key, value.strip() if isinstance(value, str) else value)
            return True

    def referrals(self) -> list[ReferralRow]:
        with Session(self.engine) as session:
            rows = session.scalars(select(Referral).order_by(Referral.tip_received_at.desc())).all()
            return [
                ReferralRow(
                    row.id,
                    row.status,
                    row.tip_received_at,
                    row.contact_id,
                    row.listing_id,
                    row.off_market_opportunity_id,
                    row.notes,
                )
                for row in rows
            ]

    def create_referral(
        self,
        *,
        contact_id: str | None = None,
        listing_id: str | None = None,
        opportunity_id: str | None = None,
        notes: str = "",
    ) -> str:
        if listing_id and opportunity_id:
            raise ValueError("En hänvisning kan inte peka på både annons och off-market-möjlighet.")
        with Session(self.engine) as session, session.begin():
            row = Referral(
                contact_id=contact_id,
                listing_id=listing_id,
                off_market_opportunity_id=opportunity_id,
                status="new",
                notes=notes.strip() or None,
            )
            session.add(row)
            session.flush()
            return row.id

    def add_referral_event(
        self,
        referral_id: str,
        *,
        event_type: str,
        notes: str = "",
        next_follow_up_at: datetime | None = None,
    ) -> str:
        if not event_type.strip():
            raise ValueError("Ange typ av uppföljning.")
        with Session(self.engine) as session, session.begin():
            if session.get(Referral, referral_id) is None:
                raise ValueError("Hänvisningen finns inte.")
            event = ReferralEvent(
                referral_id=referral_id,
                event_type=event_type.strip(),
                notes=notes.strip() or None,
                next_follow_up_at=next_follow_up_at,
            )
            session.add(event)
            session.flush()
            return event.id

    def delete_referral(self, referral_id: str) -> bool:
        with Session(self.engine) as session, session.begin():
            row = session.get(Referral, referral_id)
            if row is None:
                return False
            session.query(ReferralEvent).filter(ReferralEvent.referral_id == referral_id).delete()
            session.delete(row)
            return True

    def update_referral(self, referral_id: str, *, status: str, notes: str = "") -> bool:
        if status not in {"new", "contacted", "follow_up", "closed"}:
            raise ValueError("Ogiltig hänvisningsstatus.")
        with Session(self.engine) as session, session.begin():
            row = session.get(Referral, referral_id)
            if row is None:
                return False
            row.status = status
            row.notes = notes.strip() or None
            return True

    def due_contacts(self, *, now: datetime | None = None) -> list[ContactRow]:
        at = now or datetime.now(UTC)
        at = at.replace(tzinfo=UTC) if at.tzinfo is None else at.astimezone(UTC)
        due: list[ContactRow] = []
        for row in self.contacts():
            if row.follow_up_at is None:
                continue
            follow_up = (
                row.follow_up_at.replace(tzinfo=UTC)
                if row.follow_up_at.tzinfo is None
                else row.follow_up_at.astimezone(UTC)
            )
            if follow_up <= at:
                due.append(row)
        return due
