"""Evidence-backed manual listing review and explainable score persistence."""

from __future__ import annotations

import re
from dataclasses import dataclass
from datetime import UTC, date, datetime

from sqlalchemy import select
from sqlalchemy.engine import Engine
from sqlalchemy.orm import Session

from housing_hunter.config.settings import AppSettings
from housing_hunter.database.models import (
    CriterionEvaluation,
    EvaluationResult,
    EventLog,
    Listing,
    ListingObservation,
    ListingSource,
    ScoreExplanation,
    VerificationHistory,
)
from housing_hunter.notifications.service import record_notification

HARD_CRITERIA = (
    "location",
    "budget",
    "rooms",
    "contract",
    "duration",
    "allocation_method",
    "queue",
)
SCORE_CRITERIA = (
    "availability",
    "direct_contact",
    "application_procedure",
    "publication_date",
)
REVIEW_CRITERIA = HARD_CRITERIA + SCORE_CRITERIA
RULESET_VERSION = "manual-review-v1"
ACCEPTED_ALLOCATION_METHODS = frozenset(
    {
        "direct_application",
        "expression_of_interest",
        "first_come_first_served",
        "lottery",
        "landlord_selection",
    }
)
ALLOCATION_METHOD_CHOICES = ACCEPTED_ALLOCATION_METHODS | {
    "queue_points",
    "queue_time",
    "other",
}


@dataclass(frozen=True, slots=True)
class CriterionDecision:
    result: str = "unknown"
    evidence: str = ""
    reason: str = ""


@dataclass(frozen=True, slots=True)
class ListingReviewRecord:
    id: str
    original_url: str | None
    area: str | None
    base_rent_sek: int | None
    mandatory_charges_sek: int | None
    total_cost_sek: int | None
    total_cost_verified: bool
    rooms: int | None
    living_area_sqm: float | None
    contract_type: str | None
    duration_type: str | None
    allocation_method: str | None
    availability_date: date | None
    publication_date: date | None
    phone: str | None
    organizational_email: str | None
    queue_requirement: str | None
    application_procedure: str | None
    employment_requirement: str | None
    income_requirement: str | None
    credit_requirement: str | None
    match_classification: str
    match_score: int | None
    criteria: dict[str, CriterionDecision]
    factor_points: dict[str, int]
    score_reasons: dict[str, str]


class ListingReviewService:
    """Store facts and user-entered evidence; derive classification from tri-state decisions."""

    def __init__(self, engine: Engine) -> None:
        self.engine = engine

    def get(self, listing_id: str) -> ListingReviewRecord | None:
        with Session(self.engine) as session:
            listing = session.get(Listing, listing_id)
            if listing is None:
                return None
            source_url = session.scalar(
                select(ListingSource.original_url)
                .where(ListingSource.listing_id == listing_id)
                .order_by(ListingSource.is_primary.desc(), ListingSource.observed_at.desc())
                .limit(1)
            )
            latest: dict[str, CriterionDecision] = {}
            rows = session.scalars(
                select(CriterionEvaluation)
                .where(CriterionEvaluation.listing_id == listing_id)
                .order_by(CriterionEvaluation.evaluated_at.desc(), CriterionEvaluation.id)
            ).all()
            for row in rows:
                if row.criterion_key not in latest:
                    result = (
                        row.result.value
                        if isinstance(row.result, EvaluationResult)
                        else str(row.result)
                    )
                    latest[row.criterion_key] = CriterionDecision(
                        result=result,
                        evidence=row.evidence_reference or "",
                        reason=row.reason,
                    )
            score = session.scalar(
                select(ScoreExplanation)
                .where(ScoreExplanation.listing_id == listing_id)
                .order_by(ScoreExplanation.calculated_at.desc(), ScoreExplanation.id)
                .limit(1)
            )
            return ListingReviewRecord(
                id=listing.id,
                original_url=source_url,
                area=listing.area,
                base_rent_sek=listing.base_rent_sek,
                mandatory_charges_sek=listing.mandatory_charges_sek,
                total_cost_sek=listing.total_cost_sek,
                total_cost_verified=listing.total_cost_verified,
                rooms=listing.rooms,
                living_area_sqm=listing.living_area_sqm,
                contract_type=listing.contract_type,
                duration_type=listing.duration_type,
                allocation_method=listing.allocation_method,
                availability_date=listing.availability_date,
                publication_date=listing.publication_date,
                phone=listing.phone,
                organizational_email=listing.organizational_email,
                queue_requirement=listing.queue_requirement,
                application_procedure=listing.application_procedure,
                employment_requirement=listing.employment_requirement,
                income_requirement=listing.income_requirement,
                credit_requirement=listing.credit_requirement,
                match_classification=listing.match_classification,
                match_score=listing.match_score,
                criteria=latest,
                factor_points=score.factor_points if score else {},
                score_reasons=score.reasons if score else {},
            )

    def save(
        self,
        listing_id: str,
        *,
        facts: dict[str, object],
        decisions: dict[str, CriterionDecision],
        settings: AppSettings,
        now: datetime | None = None,
    ) -> tuple[str, int]:
        """Persist reviewed facts, criterion evidence, classification, and score atomically."""
        allowed_facts = {
            "area",
            "base_rent_sek",
            "mandatory_charges_sek",
            "total_cost_sek",
            "total_cost_verified",
            "rooms",
            "living_area_sqm",
            "contract_type",
            "duration_type",
            "allocation_method",
            "availability_date",
            "publication_date",
            "phone",
            "organizational_email",
            "queue_requirement",
            "application_procedure",
            "employment_requirement",
            "income_requirement",
            "credit_requirement",
        }
        if set(facts) != allowed_facts:
            raise ValueError("Listing review must include all editable listing facts.")
        if set(decisions) != set(REVIEW_CRITERIA):
            raise ValueError("Every review criterion must have an explicit tri-state result.")
        for key, decision in decisions.items():
            if decision.result not in {result.value for result in EvaluationResult}:
                raise ValueError(f"Invalid result for criterion {key}.")
            if decision.result != EvaluationResult.UNKNOWN.value and not decision.evidence.strip():
                raise ValueError(f"Evidence is required for reviewed criterion {key}.")
            if len(decision.evidence) > 2_000:
                raise ValueError("Criterion evidence must be 2,000 characters or fewer.")
        self._validate_facts(facts)
        self._validate_decisions(facts, decisions, settings)

        at = now or datetime.now(UTC)
        hard_results = [decisions[key].result for key in HARD_CRITERIA]
        classification = (
            "excluded"
            if EvaluationResult.FAIL.value in hard_results
            else "verified"
            if all(result == EvaluationResult.PASS.value for result in hard_results)
            else "unverified"
        )
        points, reasons = self._score(facts, decisions, settings, at.date())
        score = sum(points.values())

        with Session(self.engine) as session, session.begin():
            listing = session.get(Listing, listing_id)
            if listing is None:
                raise ValueError("Annonsen finns inte.")
            previous_classification = listing.match_classification
            source = session.scalar(
                select(ListingSource)
                .where(ListingSource.listing_id == listing_id)
                .order_by(ListingSource.is_primary.desc(), ListingSource.observed_at.desc())
                .limit(1)
            )
            for field, value in facts.items():
                previous = getattr(listing, field)
                normalized = value.strip() or None if isinstance(value, str) else value
                if previous != normalized and source is not None:
                    session.add(
                        ListingObservation(
                            listing_source_id=source.id,
                            observed_at=at,
                            field_name=field,
                            old_value=str(previous) if previous is not None else None,
                            new_value=str(normalized) if normalized is not None else None,
                            evidence_reference=source.original_url,
                        )
                    )
                setattr(listing, field, normalized)
                if (
                    field == "availability_date"
                    and previous is not None
                    and normalized is not None
                    and previous != normalized
                ):
                    record_notification(
                        session,
                        preferences=settings.notification_preferences,
                        preference_key="availability_changes",
                        notification_type="availability_changed",
                        object_type="listing",
                        object_id=listing_id,
                        dedupe_key=(f"availability-change:{listing_id}:{previous}:{normalized}"),
                        settings_snapshot={
                            "previous": str(previous),
                            "current": str(normalized),
                        },
                    )
            listing.match_classification = classification
            listing.match_score = score
            listing.last_verified_at = at
            for key, decision in decisions.items():
                result = EvaluationResult(decision.result)
                hard = key in HARD_CRITERIA
                reason = self._reason(key, result, hard)
                session.add(
                    CriterionEvaluation(
                        listing_id=listing_id,
                        criterion_key=key,
                        result=result,
                        reason=reason,
                        evidence_reference=decision.evidence.strip() or None,
                        evaluated_at=at,
                        ruleset_version=RULESET_VERSION,
                    )
                )
                if hard:
                    session.add(
                        VerificationHistory(
                            listing_id=listing_id,
                            field_name=key,
                            result=result,
                            evidence_url=source.original_url if source else None,
                            evidence_text=decision.evidence.strip() or None,
                            source_id=source.source_id if source else listing.source_id,
                            verified_at=at,
                            verified_by="user_review",
                        )
                    )
            session.add(
                ScoreExplanation(
                    listing_id=listing_id,
                    ruleset_version=RULESET_VERSION,
                    total_points=score,
                    factor_points=points,
                    reasons=reasons,
                    calculated_at=at,
                )
            )
            session.add(
                EventLog(
                    level="info",
                    event_type="listing_reviewed",
                    message=f"Annons granskad manuellt: {classification}.",
                    context={"classification": classification, "score": score},
                )
            )
            if classification == "verified" and previous_classification != "verified":
                record_notification(
                    session,
                    preferences=settings.notification_preferences,
                    preference_key="new_apartments",
                    notification_type="new_apartment",
                    object_type="listing",
                    object_id=listing_id,
                    dedupe_key=f"new-apartment:{listing_id}",
                )
        return classification, score

    @staticmethod
    def _validate_facts(facts: dict[str, object]) -> None:
        for field in (
            "area",
            "contract_type",
            "duration_type",
            "allocation_method",
            "phone",
            "organizational_email",
            "queue_requirement",
            "application_procedure",
            "employment_requirement",
            "income_requirement",
            "credit_requirement",
        ):
            if facts[field] is not None and not isinstance(facts[field], str):
                raise ValueError(f"{field} must be text.")
        for field in ("base_rent_sek", "total_cost_sek"):
            value = facts[field]
            if value is not None and (
                not isinstance(value, int) or isinstance(value, bool) or value <= 0
            ):
                raise ValueError(f"{field} must be a positive whole number.")
        charges = facts["mandatory_charges_sek"]
        if charges is not None and (
            not isinstance(charges, int) or isinstance(charges, bool) or charges < 0
        ):
            raise ValueError("mandatory_charges_sek must be a non-negative whole number.")
        if facts["total_cost_verified"] and facts["total_cost_sek"] is None:
            raise ValueError("A verified total monthly cost is required for the budget criterion.")
        base_rent = facts["base_rent_sek"]
        total_cost = facts["total_cost_sek"]
        if (
            facts["total_cost_verified"]
            and isinstance(base_rent, int)
            and charges is not None
            and isinstance(total_cost, int)
            and total_cost != base_rent + charges
        ):
            raise ValueError(
                "Verified total cost must equal base rent plus known mandatory charges."
            )
        if (
            facts["total_cost_verified"]
            and isinstance(base_rent, int)
            and isinstance(total_cost, int)
            and total_cost < base_rent
        ):
            raise ValueError("Verified total monthly cost cannot be lower than base rent.")
        if facts["rooms"] is not None and (
            not isinstance(facts["rooms"], int)
            or isinstance(facts["rooms"], bool)
            or facts["rooms"] < 1
        ):
            raise ValueError("rooms must be a positive whole number.")
        area = facts["living_area_sqm"]
        if area is not None and (
            not isinstance(area, (float, int)) or isinstance(area, bool) or area <= 0
        ):
            raise ValueError("living_area_sqm must be positive.")
        if not isinstance(facts["total_cost_verified"], bool):
            raise ValueError("total_cost_verified must be a boolean.")
        email = facts["organizational_email"]
        if email and (
            not isinstance(email, str) or not re.fullmatch(r"[^@\s]+@[^@\s]+\.[^@\s]+", email)
        ):
            raise ValueError("Ange en giltig e-postadress för företaget.")
        allocation = facts["allocation_method"]
        if allocation is not None and allocation not in ALLOCATION_METHOD_CHOICES:
            raise ValueError("Välj en känd ansökningsmetod eller lämna den okänd.")
        for field in ("availability_date", "publication_date"):
            if facts[field] is not None and not isinstance(facts[field], date):
                raise ValueError(f"{field} must be a date.")

    @staticmethod
    def _validate_decisions(
        facts: dict[str, object],
        decisions: dict[str, CriterionDecision],
        settings: AppSettings,
    ) -> None:
        def require(condition: bool, key: str, message: str) -> None:
            if decisions[key].result == EvaluationResult.PASS.value and not condition:
                raise ValueError(message)

        area = facts["area"]
        require(
            isinstance(area, str)
            and area.casefold() in {location.casefold() for location in settings.locations},
            "location",
            "Plats kan bara godkännas när den matchar ett inställt sökområde.",
        )
        total_cost = facts["total_cost_sek"]
        require(
            facts["total_cost_verified"] is True
            and isinstance(total_cost, int)
            and total_cost <= settings.max_monthly_cost_sek,
            "budget",
            "Budget kan bara godkännas när verifierad total månadskostnad ryms inom budget.",
        )
        rooms = facts["rooms"]
        require(
            isinstance(rooms, int) and settings.min_rooms <= rooms <= settings.max_rooms,
            "rooms",
            "Rum kan bara godkännas när antalet ryms inom det inställda intervallet.",
        )
        contract = facts["contract_type"]
        require(
            isinstance(contract, str)
            and (settings.contract_type == "any" or contract == settings.contract_type),
            "contract",
            "Uthyrningsformen saknas eller matchar inte sökkravet.",
        )
        duration = facts["duration_type"]
        require(
            isinstance(duration, str)
            and (settings.duration_type == "any" or duration == settings.duration_type),
            "duration",
            "Avtalstiden saknas eller matchar inte sökkravet.",
        )
        queue = facts["queue_requirement"]
        accepted_queue = "required" if settings.queue_points_required else "not_required"
        require(
            queue == accepted_queue,
            "queue",
            "Kökravet saknas eller matchar inte sökkravet.",
        )
        allocation_method = facts["allocation_method"]
        require(
            isinstance(allocation_method, str)
            and allocation_method in ACCEPTED_ALLOCATION_METHODS
            and queue == "not_required",
            "allocation_method",
            "Välj en verifierad tillåten metod utan köpoäng eller kötidskrav.",
        )
        if decisions["allocation_method"].result == EvaluationResult.FAIL.value and (
            allocation_method is None or allocation_method in ACCEPTED_ALLOCATION_METHODS
        ):
            raise ValueError("Underkänd metod måste vara känd och inte vara en tillåten metod.")
        availability = facts["availability_date"]
        require(
            isinstance(availability, date),
            "availability",
            "Inflyttningsdatum måste finnas för att godkännas.",
        )
        require(
            bool(facts["phone"] or facts["organizational_email"]),
            "direct_contact",
            "Lägg till telefon eller företags-e-post innan direktkontakt godkänns.",
        )
        require(
            bool(facts["application_procedure"]),
            "application_procedure",
            "Ange ansökningsvägen innan den godkänns.",
        )
        require(
            isinstance(facts["publication_date"], date),
            "publication_date",
            "Publiceringsdatum måste finnas innan det godkänns.",
        )

    @staticmethod
    def _score(
        facts: dict[str, object],
        decisions: dict[str, CriterionDecision],
        settings: AppSettings,
        today: date,
    ) -> tuple[dict[str, int], dict[str, str]]:
        weights = settings.score_weights
        points = {key: 0 for key in weights}
        reasons = {key: "Saknar verifierat underlag" for key in weights}
        if decisions["queue"].result == "pass" and facts["queue_requirement"] == "not_required":
            points["queue_free"] = weights["queue_free"]
            reasons["queue_free"] = "Köfri tilldelning har granskats mot angiven evidens"
        cost = facts["total_cost_sek"]
        if facts["total_cost_verified"] and isinstance(cost, int):
            remaining = max(0.0, 1.0 - cost / settings.max_monthly_cost_sek)
            points["rent_vs_budget"] = round(weights["rent_vs_budget"] * remaining)
            reasons["rent_vs_budget"] = (
                f"Verifierad totalkostnad {cost} kr jämförd med budget "
                f"{settings.max_monthly_cost_sek} kr"
            )
        availability = facts["availability_date"]
        if decisions["availability"].result == "pass" and isinstance(availability, date):
            days = (availability - today).days
            if days <= 0:
                ratio = 1.0
            elif days <= 14:
                ratio = 0.8
            elif days <= 30:
                ratio = 0.6
            elif days <= 90:
                ratio = 0.3
            else:
                ratio = 0.0
            points["immediate_availability"] = round(weights["immediate_availability"] * ratio)
            reasons["immediate_availability"] = (
                "Tillgänglig nu eller snart" if ratio else "Tillgängligheten ligger längre fram"
            )
        if decisions["contract"].result == "pass" and decisions["duration"].result == "pass":
            points["confirmed_contract"] = weights["confirmed_contract"]
            reasons["confirmed_contract"] = "Förstahandsform och tillsvidare har granskats"
        if decisions["direct_contact"].result == "pass" and (
            facts["phone"] or facts["organizational_email"]
        ):
            points["direct_landlord_contact"] = weights["direct_landlord_contact"]
            reasons["direct_landlord_contact"] = "Direkt företagskontakt har verifierats"
        if decisions["application_procedure"].result == "pass" and facts["application_procedure"]:
            points["verified_application_procedure"] = weights["verified_application_procedure"]
            reasons["verified_application_procedure"] = "Ansökningsvägen har granskats"
        publication = facts["publication_date"]
        if decisions["publication_date"].result == "pass" and isinstance(publication, date):
            age = max(0, (today - publication).days)
            ratio = 1.0 if age <= 7 else 0.7 if age <= 14 else 0.4 if age <= 30 else 0.0
            points["publication_recency"] = round(weights["publication_recency"] * ratio)
            reasons["publication_recency"] = f"Publicerad för {age} dagar sedan"
        if decisions["rooms"].result == "pass":
            points["room_fit"] = weights["room_fit"]
            reasons["room_fit"] = "Rumsantalet matchar sökintervallet"
        return points, reasons

    @staticmethod
    def _reason(key: str, result: EvaluationResult, hard: bool) -> str:
        labels = {"pass": "Godkänt", "fail": "Underkänt", "unknown": "Okänt"}
        scope = "Hårt filter" if hard else "Poängfaktor"
        return f"{scope}: {labels[result.value]} ({key})"
