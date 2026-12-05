"""Tri-state criteria and explainable scoring for parsed listing facts."""

from __future__ import annotations

from dataclasses import dataclass

from housing_hunter.config.settings import AppSettings
from housing_hunter.database.models import EvaluationResult
from housing_hunter.intelligence.parsers import ParsedListing

RULESET_VERSION = "hh-match-v1"


@dataclass(frozen=True, slots=True)
class Criterion:
    key: str
    result: EvaluationResult
    reason: str
    evidence: str | None


@dataclass(frozen=True, slots=True)
class Evaluation:
    classification: str
    score: int
    criteria: tuple[Criterion, ...]
    factor_points: dict[str, int]
    reasons: dict[str, str]


def evaluate(parsed: ParsedListing, settings: AppSettings) -> Evaluation:
    """Unknown facts never pass; budget requires verified complete monthly cost."""
    criteria: list[Criterion] = []

    def criterion(key: str, value: bool | None, reason: str, evidence: str | None = None) -> None:
        result = (
            EvaluationResult.UNKNOWN
            if value is None
            else (EvaluationResult.PASS if value else EvaluationResult.FAIL)
        )
        criteria.append(Criterion(key, result, reason, evidence))

    place = str(parsed.location.value).casefold() if parsed.location.value else None
    criterion(
        "location",
        place in {p.casefold() for p in settings.locations} if place else None,
        "Plats matchar sökområde" if place else "Plats okänd",
        parsed.location.evidence,
    )
    # A pasted base rent alone does not establish total recurring cost.
    criterion("budget", None, "Total månadskostnad är inte verifierad", parsed.rent_sek.evidence)
    rooms = parsed.rooms.value
    criterion(
        "rooms",
        settings.min_rooms <= rooms <= settings.max_rooms if isinstance(rooms, int) else None,
        "Antal rum inom intervallet" if isinstance(rooms, int) else "Antal rum okänt",
        parsed.rooms.evidence,
    )
    criterion(
        "contract",
        parsed.contract_type.value == settings.contract_type
        if parsed.contract_type.value
        else None,
        "Avtalstyp matchar" if parsed.contract_type.value else "Avtalstyp okänd",
        parsed.contract_type.evidence,
    )
    criterion(
        "duration",
        parsed.duration_type.value == settings.duration_type
        if parsed.duration_type.value
        else None,
        "Avtalstid matchar" if parsed.duration_type.value else "Avtalstid okänd",
        parsed.duration_type.evidence,
    )
    queue_value = parsed.queue_requirement.value
    queue_pass = (
        queue_value == "not_required"
        if not settings.queue_points_required
        else queue_value == "required"
    )
    criterion(
        "queue",
        queue_pass if queue_value else None,
        "Kökrav matchar" if queue_value else "Kökrav okänt",
        parsed.queue_requirement.evidence,
    )
    results = [c.result for c in criteria]
    classification = (
        "excluded"
        if EvaluationResult.FAIL in results
        else (
            "verified"
            if all(result == EvaluationResult.PASS for result in results)
            else "unverified"
        )
    )
    factor_points = {key: 0 for key in settings.score_weights}
    reasons = {key: "Okänt eller saknar verifierat underlag" for key in settings.score_weights}
    if queue_value == "not_required":
        factor_points["queue_free"] = settings.score_weights["queue_free"]
        reasons["queue_free"] = "Annonsen anger uttryckligen att kö inte krävs"
    if (
        parsed.contract_type.value == settings.contract_type
        and parsed.contract_type.value is not None
    ):
        factor_points["confirmed_contract"] = settings.score_weights["confirmed_contract"]
        reasons["confirmed_contract"] = "Annonsen anger uttryckligen önskad avtalstyp"
    if (
        parsed.duration_type.value == settings.duration_type
        and parsed.duration_type.value is not None
    ):
        factor_points["confirmed_contract"] = max(
            factor_points["confirmed_contract"], settings.score_weights["confirmed_contract"]
        )
        reasons["confirmed_contract"] = "Avtalstyp och avtalstid matchar uttryckligen"
    if isinstance(rooms, int) and settings.min_rooms <= rooms <= settings.max_rooms:
        factor_points["room_fit"] = settings.score_weights["room_fit"]
        reasons["room_fit"] = "Antal rum ligger inom önskat intervall"
    total = sum(factor_points.values())
    return Evaluation(classification, total, tuple(criteria), factor_points, reasons)
