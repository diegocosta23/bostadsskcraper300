"""Fail-closed source eligibility and same-origin target checks."""

from __future__ import annotations

from urllib.parse import urlsplit

from housing_hunter.database.models import Source, SourceAccessMethod, SourceStatus
from housing_hunter.sources.errors import SourcePolicyError, UnsafeTargetError

AUTOMATED_ACCESS_METHODS = frozenset(
    {
        SourceAccessMethod.OFFICIAL_API,
        SourceAccessMethod.FEED,
        SourceAccessMethod.EMAIL_ALERT,
        SourceAccessMethod.PERMITTED_HTML,
    }
)
HTTP_ACCESS_METHODS = frozenset(
    {
        SourceAccessMethod.OFFICIAL_API,
        SourceAccessMethod.FEED,
        SourceAccessMethod.PERMITTED_HTML,
    }
)
ALLOWED_ROBOTS_RESULTS = frozenset({"allowed", "no_robots_file"})


def assert_source_eligible(
    source: Source,
    *,
    allowed_methods: frozenset[SourceAccessMethod] = AUTOMATED_ACCESS_METHODS,
) -> None:
    """Require explicit review, approval, and an eligible automated access method."""
    if source.status != SourceStatus.APPROVED:
        raise SourcePolicyError("Source is not approved for automated access.")
    if source.access_method not in allowed_methods:
        raise SourcePolicyError(
            f"Access method {source.access_method.value!r} cannot use this automated adapter."
        )
    if not source.reviewer or source.approved_at is None:
        raise SourcePolicyError("Approval metadata is incomplete.")
    if source.terms_checked_at is None or not (source.terms_summary or "").strip():
        raise SourcePolicyError("Current terms review must be recorded before access.")
    if not source.terms_allow_automation:
        raise SourcePolicyError("Recorded source terms do not permit automated access.")
    if source.robots_checked_at is None or source.robots_result not in ALLOWED_ROBOTS_RESULTS:
        raise SourcePolicyError("A current, permissive robots review is required before access.")


def validate_source_origin(source: Source) -> tuple[str, str, int | None]:
    """Return normalized scheme, host, and port for a safe reviewed source URL."""
    parsed = urlsplit(source.base_url)
    if (
        parsed.scheme not in {"http", "https"}
        or not parsed.hostname
        or parsed.username is not None
        or parsed.password is not None
    ):
        raise SourcePolicyError("Source base URL must be an HTTP(S) URL without credentials.")
    try:
        port = parsed.port
    except ValueError as exc:
        raise SourcePolicyError("Source base URL has an invalid port.") from exc
    return parsed.scheme.lower(), parsed.hostname.encode("idna").decode("ascii").lower(), port


def assert_target_in_source(source: Source, url: str) -> None:
    """Prevent a source adapter from fetching URLs outside the reviewed origin."""
    expected_scheme, expected_host, expected_port = validate_source_origin(source)
    parsed = urlsplit(url)
    try:
        actual_port = parsed.port
    except ValueError as exc:
        raise UnsafeTargetError("Target URL has an invalid port.") from exc
    if (
        parsed.scheme.lower() not in {"http", "https"}
        or not parsed.hostname
        or parsed.username is not None
        or parsed.password is not None
    ):
        raise UnsafeTargetError("Target must be an HTTP(S) URL without credentials.")
    actual_host = parsed.hostname.encode("idna").decode("ascii").lower()
    default_port = 443 if expected_scheme == "https" else 80
    actual_default = 443 if parsed.scheme.lower() == "https" else 80
    source_port = expected_port or default_port
    target_port = actual_port or actual_default
    if (
        parsed.scheme.lower() != expected_scheme
        or actual_host != expected_host
        or target_port != source_port
    ):
        raise UnsafeTargetError("Target URL must stay on the reviewed source origin.")
