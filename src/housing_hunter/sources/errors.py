"""Structured failures raised by the source-access boundary."""

from __future__ import annotations


class SourceAccessError(RuntimeError):
    """Base error for a source request denied or unable to complete safely."""


class SourcePolicyError(SourceAccessError):
    """Raised when source approval or access-method policy is not satisfied."""


class RobotsDeniedError(SourceAccessError):
    """Raised when robots policy blocks a path or cannot be verified."""


class AccessDeniedError(SourceAccessError):
    """Raised for authentication, explicit blocks, or anti-bot challenges."""


class UnsafeTargetError(SourceAccessError):
    """Raised when the requested target leaves the reviewed source origin."""


class ResponseTooLargeError(SourceAccessError):
    """Raised when a source response exceeds the configured byte ceiling."""


class RetryExhaustedError(SourceAccessError):
    """Raised after bounded retries fail to retrieve a source response."""
