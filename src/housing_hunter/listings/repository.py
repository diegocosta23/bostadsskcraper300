"""Database-side filtering, sorting, pagination, and listing mutations."""

from __future__ import annotations

from collections.abc import Iterator
from dataclasses import dataclass, replace
from datetime import date, datetime
from typing import Any

from sqlalchemy import case, func, or_, select, update
from sqlalchemy.engine import Engine
from sqlalchemy.orm import Session

from housing_hunter.database.models import Landlord, Listing, ListingSource, ListingStatus


@dataclass(frozen=True, slots=True)
class ListingQuery:
    """Immutable filters and server-side ordering for a listing result page."""

    search_text: str = ""
    area: str = ""
    status: str | None = None
    match_classification: str | None = None
    page: int = 0
    page_size: int = 200
    sort_column: int = 0
    descending: bool = False


@dataclass(frozen=True, slots=True)
class ListingRecord:
    """Detached row data used by the Qt view and export routines."""

    id: str
    base_rent_sek: int | None
    mandatory_charges_sek: int | None
    total_cost_sek: int | None
    total_cost_verified: bool
    area: str | None
    address: str | None
    rooms: int | None
    living_area_sqm: float | None
    contract_type: str | None
    landlord_name: str | None
    phone: str | None
    organizational_email: str | None
    publication_date: date | None
    queue_requirement: str | None
    application_procedure: str | None
    status: str
    match_classification: str
    match_score: int | None
    original_url: str | None
    last_verified_at: datetime | None
    is_favorite: bool

    @property
    def sort_rent_sek(self) -> int | None:
        """Return verified total monthly cost, or base rent as an unverified fallback."""
        if self.total_cost_verified and self.total_cost_sek is not None:
            return self.total_cost_sek
        return self.base_rent_sek


class ListingRepository:
    """Read and update listings using short-lived SQLAlchemy sessions."""

    def __init__(self, engine: Engine) -> None:
        self.engine = engine

    @staticmethod
    def _filters(query: ListingQuery) -> list[Any]:
        filters: list[Any] = []
        if query.status:
            filters.append(Listing.status == ListingStatus(query.status))
        if query.match_classification:
            if query.match_classification not in {"verified", "unverified", "excluded"}:
                raise ValueError("Invalid match classification.")
            filters.append(Listing.match_classification == query.match_classification)
        if query.area.strip():
            filters.append(Listing.area.ilike(f"%{query.area.strip()}%"))
        search = query.search_text.strip()
        if search:
            pattern = f"%{search}%"
            filters.append(
                or_(
                    Listing.address.ilike(pattern),
                    Listing.area.ilike(pattern),
                    Listing.phone.ilike(pattern),
                    Listing.organizational_email.ilike(pattern),
                    Listing.contract_type.ilike(pattern),
                    Listing.queue_requirement.ilike(pattern),
                    Landlord.name.ilike(pattern),
                )
            )
        return filters

    @staticmethod
    def _url_expression() -> Any:
        return (
            select(ListingSource.original_url)
            .where(ListingSource.listing_id == Listing.id)
            .order_by(ListingSource.is_primary.desc(), ListingSource.observed_at.desc())
            .limit(1)
            .scalar_subquery()
        )

    @staticmethod
    def _sort_expressions(url_expression: Any) -> tuple[Any, ...]:
        verified_total = case(
            (Listing.total_cost_verified.is_(True), Listing.total_cost_sek),
            else_=None,
        )
        rent_value = func.coalesce(verified_total, Listing.base_rent_sek)
        return (
            rent_value,
            Listing.area,
            Listing.address,
            Listing.rooms,
            Listing.living_area_sqm,
            Listing.contract_type,
            Landlord.name,
            Listing.phone,
            Listing.organizational_email,
            Listing.publication_date,
            Listing.queue_requirement,
            Listing.status,
            url_expression,
            Listing.last_verified_at,
        )

    def fetch_page(self, query: ListingQuery) -> tuple[list[ListingRecord], int]:
        """Fetch one filtered page and its total count, sorted by SQLite."""
        if query.page < 0 or not 1 <= query.page_size <= 2_000:
            raise ValueError("Page must be non-negative and page size must be 1–2,000.")
        if not 0 <= query.sort_column < 14:
            raise ValueError("Invalid listing sort column.")

        filters = self._filters(query)
        url_expression = self._url_expression()
        sort_expression = self._sort_expressions(url_expression)[query.sort_column]
        direction = sort_expression.desc() if query.descending else sort_expression.asc()
        order_terms = [direction, Listing.id.asc()]
        if query.sort_column == 0:
            order_terms.insert(0, case((sort_expression.is_(None), 1), else_=0).asc())

        statement = (
            select(
                Listing.id,
                Listing.base_rent_sek,
                Listing.mandatory_charges_sek,
                Listing.total_cost_sek,
                Listing.total_cost_verified,
                Listing.area,
                Listing.address,
                Listing.rooms,
                Listing.living_area_sqm,
                Listing.contract_type,
                Landlord.name.label("landlord_name"),
                Listing.phone,
                Listing.organizational_email,
                Listing.publication_date,
                Listing.queue_requirement,
                Listing.application_procedure,
                Listing.status,
                Listing.match_classification,
                Listing.match_score,
                url_expression.label("original_url"),
                Listing.last_verified_at,
                Listing.is_favorite,
            )
            .select_from(Listing)
            .outerjoin(Landlord, Listing.landlord_id == Landlord.id)
            .where(*filters)
            .order_by(*order_terms)
            .limit(query.page_size)
            .offset(query.page * query.page_size)
        )
        count_statement = (
            select(func.count(Listing.id))
            .select_from(Listing)
            .outerjoin(Landlord, Listing.landlord_id == Landlord.id)
            .where(*filters)
        )

        with Session(self.engine) as session:
            total = session.scalar(count_statement) or 0
            rows = session.execute(statement).mappings().all()
        return [self._record(row) for row in rows], total

    def iter_all(self, query: ListingQuery, *, chunk_size: int = 1_000) -> Iterator[ListingRecord]:
        """Yield all matching records in bounded pages for export."""
        page = 0
        while True:
            rows, total = self.fetch_page(replace(query, page=page, page_size=chunk_size))
            if not rows:
                return
            yield from rows
            page += 1
            if page * chunk_size >= total:
                return

    def set_favorite(self, listing_id: str, favorite: bool) -> bool:
        """Update a listing favorite flag and return whether a row was changed."""
        with Session(self.engine) as session, session.begin():
            exists = session.scalar(select(Listing.id).where(Listing.id == listing_id))
            if exists is None:
                return False
            session.execute(
                update(Listing).where(Listing.id == listing_id).values(is_favorite=favorite)
            )
            return True

    def set_status(self, listing_id: str, status: ListingStatus | str) -> bool:
        """Set the application workflow status independently from match classification."""
        try:
            normalized = status if isinstance(status, ListingStatus) else ListingStatus(status)
        except ValueError as exc:
            raise ValueError("Ogiltig arbetsstatus för annonsen.") from exc
        with Session(self.engine) as session, session.begin():
            listing = session.get(Listing, listing_id)
            if listing is None:
                return False
            listing.status = normalized
            return True

    def fetch_detail(self, listing_id: str) -> ListingRecord | None:
        """Return one detached listing row for the details dialog."""
        query = ListingQuery(search_text="", page=0, page_size=1)
        filters = [Listing.id == listing_id]
        url_expression = self._url_expression()
        statement = (
            select(
                Listing.id,
                Listing.base_rent_sek,
                Listing.mandatory_charges_sek,
                Listing.total_cost_sek,
                Listing.total_cost_verified,
                Listing.area,
                Listing.address,
                Listing.rooms,
                Listing.living_area_sqm,
                Listing.contract_type,
                Landlord.name.label("landlord_name"),
                Listing.phone,
                Listing.organizational_email,
                Listing.publication_date,
                Listing.queue_requirement,
                Listing.application_procedure,
                Listing.status,
                Listing.match_classification,
                Listing.match_score,
                url_expression.label("original_url"),
                Listing.last_verified_at,
                Listing.is_favorite,
            )
            .select_from(Listing)
            .outerjoin(Landlord, Listing.landlord_id == Landlord.id)
            .where(*filters)
            .limit(query.page_size)
        )
        with Session(self.engine) as session:
            row = session.execute(statement).mappings().first()
        return self._record(row) if row is not None else None

    @staticmethod
    def _record(row: Any) -> ListingRecord:
        status = row["status"]
        return ListingRecord(
            id=row["id"],
            base_rent_sek=row["base_rent_sek"],
            mandatory_charges_sek=row["mandatory_charges_sek"],
            total_cost_sek=row["total_cost_sek"],
            total_cost_verified=bool(row["total_cost_verified"]),
            area=row["area"],
            address=row["address"],
            rooms=row["rooms"],
            living_area_sqm=row["living_area_sqm"],
            contract_type=row["contract_type"],
            landlord_name=row["landlord_name"],
            phone=row["phone"],
            organizational_email=row["organizational_email"],
            publication_date=row["publication_date"],
            queue_requirement=row["queue_requirement"],
            application_procedure=row["application_procedure"],
            status=status.value if isinstance(status, ListingStatus) else str(status),
            match_classification=str(row["match_classification"]),
            match_score=row["match_score"],
            original_url=row["original_url"],
            last_verified_at=row["last_verified_at"],
            is_favorite=bool(row["is_favorite"]),
        )
