"""Local parsers for user-provided Swedish listing text; never fetch URLs."""

from __future__ import annotations

import re
from collections.abc import Callable
from dataclasses import dataclass
from re import Match

from bs4 import BeautifulSoup


@dataclass(frozen=True, slots=True)
class ParsedValue:
    value: str | int | float | None
    evidence: str | None


@dataclass(frozen=True, slots=True)
class ParsedListing:
    rent_sek: ParsedValue
    rooms: ParsedValue
    area_sqm: ParsedValue
    location: ParsedValue
    contract_type: ParsedValue
    duration_type: ParsedValue
    queue_requirement: ParsedValue


def visible_text(raw: str) -> str:
    """Convert pasted HTML or text to normalized visible text, without network I/O."""
    if "<" in raw and ">" in raw:
        raw = BeautifulSoup(raw, "html.parser").get_text(" ", strip=True)
    return re.sub(r"\s+", " ", raw).strip()


def _extract(
    pattern: str, text: str, convert: Callable[[Match[str]], str | int | float]
) -> ParsedValue:
    match = re.search(pattern, text, flags=re.IGNORECASE)
    if not match:
        return ParsedValue(None, None)
    evidence = match.group(0)[:240]
    try:
        value = convert(match)
    except (ValueError, TypeError):
        return ParsedValue(None, evidence)
    return ParsedValue(value, evidence)


def _evidence(pattern: str, text: str) -> str | None:
    match = re.search(pattern, text, flags=re.IGNORECASE)
    return match.group(0) if match else None


def parse_swedish_listing(raw: str) -> ParsedListing:
    """Extract only explicit Swedish facts; ambiguity remains unknown."""
    text = visible_text(raw)
    rent = _extract(
        (
            r"(?<!\d)(\d{1,3}(?:[ .\u00a0]\d{3})+|\d{4,6})"
            r"\s*(?:kr|sek)\s*(?:/\s*(?:mån(?:ad)?|månad))?"
        ),
        text,
        lambda match: int(re.sub(r"\D", "", match.group(1))),
    )
    rooms = _extract(r"(?<!\d)(\d{1,2})\s*(?:rum|rok)\b", text, lambda match: int(match.group(1)))
    area = _extract(
        r"(?<!\d)(\d{1,3}(?:[,.]\d+)?)\s*(?:m²|m2|kvm)\b",
        text,
        lambda match: float(match.group(1).replace(",", ".")),
    )
    place_match = re.search(r"\b(Solna|Sundbyberg)\b", text, re.IGNORECASE)
    location = (
        ParsedValue(place_match.group(1).title(), place_match.group(0))
        if place_match
        else ParsedValue(None, None)
    )
    first_hand = _evidence(r"\bförstahands?(?:kontrakt)?\b|\bförsta hand\b", text)
    second_hand = _evidence(r"\bandrahand\b|\bandra hand\b", text)
    contract = (
        ParsedValue("first_hand", first_hand)
        if first_hand
        else ParsedValue("second_hand", second_hand)
        if second_hand
        else ParsedValue(None, None)
    )
    indefinite = _evidence(r"\btillsvidare\b|\butan slutdatum\b", text)
    fixed = _evidence(r"\b(?:till och med|tom)\s+\d[^ ]*", text)
    duration = (
        ParsedValue("indefinite", indefinite)
        if indefinite
        else ParsedValue("fixed", fixed)
        if fixed
        else ParsedValue(None, None)
    )
    no_queue = _evidence(r"\b(ingen kö|utan kö|kö krävs inte|köpoäng krävs inte)\b", text)
    has_queue = _evidence(r"\b(köpoäng|bostadskö|kö krävs)\b", text)
    queue = (
        ParsedValue("not_required", no_queue)
        if no_queue
        else ParsedValue("required", has_queue)
        if has_queue
        else ParsedValue(None, None)
    )
    return ParsedListing(rent, rooms, area, location, contract, duration, queue)
