"""Local landlord directory CRUD with explicit public-contact provenance."""

from __future__ import annotations

import re
from dataclasses import dataclass
from urllib.parse import urlsplit

from sqlalchemy import func, or_, select
from sqlalchemy.engine import Engine
from sqlalchemy.orm import Session

from housing_hunter.config.settings import AppSettings
from housing_hunter.database.models import Landlord, Listing
from housing_hunter.notifications.service import record_notification


@dataclass(frozen=True, slots=True)
class LandlordRecord:
    """Detached organization data for the landlord directory UI."""

    id: str
    name: str
    organization_number: str | None
    website: str | None
    business_email: str | None
    business_phone: str | None
    contact_source_url: str | None
    notes: str | None
    listing_count: int


class LandlordRepository:
    """CRUD boundary for manually verified landlord organization records."""

    _FIELDS = {
        "name",
        "organization_number",
        "website",
        "business_email",
        "business_phone",
        "contact_source_url",
        "notes",
    }

    def __init__(self, engine: Engine, settings: AppSettings | None = None) -> None:
        self.engine = engine
        self.notification_preferences = (settings or AppSettings()).notification_preferences

    def landlords(self, search: str = "") -> list[LandlordRecord]:
        """List organizations, optionally filtered by name, email, phone, or URL."""
        statement = (
            select(Landlord, func.count(Listing.id))
            .outerjoin(Listing, Listing.landlord_id == Landlord.id)
            .group_by(Landlord.id)
        )
        query = search.strip()
        if query:
            pattern = f"%{query}%"
            statement = statement.where(
                or_(
                    Landlord.name.ilike(pattern),
                    Landlord.organization_number.ilike(pattern),
                    Landlord.website.ilike(pattern),
                    Landlord.business_email.ilike(pattern),
                    Landlord.business_phone.ilike(pattern),
                    Landlord.contact_source_url.ilike(pattern),
                    Landlord.notes.ilike(pattern),
                )
            )
        statement = statement.order_by(Landlord.name.collate("NOCASE"), Landlord.id)
        with Session(self.engine) as session:
            rows = session.execute(statement).all()
            return [
                LandlordRecord(
                    id=row.id,
                    name=row.name,
                    organization_number=row.organization_number,
                    website=row.website,
                    business_email=row.business_email,
                    business_phone=row.business_phone,
                    contact_source_url=row.contact_source_url,
                    notes=row.notes,
                    listing_count=int(count),
                )
                for row, count in rows
            ]

    def get(self, landlord_id: str) -> LandlordRecord | None:
        """Return one detached landlord organization record."""
        with Session(self.engine) as session:
            row = session.get(Landlord, landlord_id)
            if row is None:
                return None
            count = session.scalar(
                select(func.count(Listing.id)).where(Listing.landlord_id == row.id)
            )
            return LandlordRecord(
                id=row.id,
                name=row.name,
                organization_number=row.organization_number,
                website=row.website,
                business_email=row.business_email,
                business_phone=row.business_phone,
                contact_source_url=row.contact_source_url,
                notes=row.notes,
                listing_count=int(count or 0),
            )

    @classmethod
    def _normalize(cls, values: dict[str, object]) -> dict[str, str | None]:
        if set(values) - cls._FIELDS:
            raise ValueError("Unsupported landlord field.")
        result: dict[str, str | None] = {}
        for field in cls._FIELDS:
            value = values.get(field, "")
            if value is None:
                result[field] = None
                continue
            if not isinstance(value, str):
                raise ValueError(f"{field} must be text.")
            normalized = value.strip()
            result[field] = normalized or None
        if not result.get("name"):
            raise ValueError("Ange hyresvärdens namn.")
        email = result.get("business_email")
        if email and not re.fullmatch(r"[^@\s]+@[^@\s]+\.[^@\s]+", email):
            raise ValueError("Ange en giltig e-postadress för företaget.")
        for field in ("website", "contact_source_url"):
            value = result[field]
            if value:
                parsed = urlsplit(value)
                if parsed.scheme not in {"http", "https"} or not parsed.hostname:
                    raise ValueError("Webbplats och källhänvisning måste vara HTTP(S)-adresser.")
                if parsed.username or parsed.password:
                    raise ValueError("Adresser får inte innehålla inloggningsuppgifter.")
        return result

    def create(self, **values: object) -> str:
        """Create a landlord; contact provenance is supplied explicitly by the user."""
        normalized = self._normalize(values)
        with Session(self.engine) as session, session.begin():
            row = Landlord(**normalized)
            session.add(row)
            session.flush()
            record_notification(
                session,
                preferences=self.notification_preferences,
                preference_key="new_landlords",
                notification_type="new_landlord",
                object_type="landlord",
                object_id=row.id,
                dedupe_key=f"new-landlord:{row.id}",
            )
            return row.id

    def update(self, landlord_id: str, **changes: object) -> bool:
        """Update a directory entry without changing linked listing records."""
        if not changes:
            return self.get(landlord_id) is not None
        current = self.get(landlord_id)
        if current is None:
            return False
        values = {field: getattr(current, field) or "" for field in self._FIELDS}
        values.update(changes)
        normalized = self._normalize(values)
        with Session(self.engine) as session, session.begin():
            row = session.get(Landlord, landlord_id)
            if row is None:
                return False
            for field, value in normalized.items():
                setattr(row, field, value)
            return True

    def delete(self, landlord_id: str) -> bool:
        """Delete an organization record; related listings retain their facts and unlink."""
        with Session(self.engine) as session, session.begin():
            row = session.get(Landlord, landlord_id)
            if row is None:
                return False
            session.delete(row)
            return True
