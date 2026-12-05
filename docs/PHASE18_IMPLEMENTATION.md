# Phase 18 — Configurable notifications and application follow-ups

## Delivered

- Added validated, persisted on/off preferences for the seven notification categories in the product specification.
- Added a reusable notification writer that enforces the category preference and a stable unique deduplication key.
- New verified apartments, new landlord records, off-market tips, referrals, availability date changes, failed scans, and due application follow-ups now create local inbox notifications when enabled.
- Added an indexed application follow-up timestamp through Alembic migration f1a4b8c2d907.
- Applications allow the user to schedule a follow-up date using the configured time zone. The user can mark a draft as sent only after the exact recipient and message have been approved, and after confirming they sent it externally. Housing Hunter sends nothing.
- Follow-up notifications are generated on the next scan run once a submitted application's date is due. Repeated runs do not duplicate the reminder for the same date.
- Updated the navigation description and Swedish guide.

## Limitations

Notifications appear in the in-app local inbox; the app does not send email, SMS, push, or Windows toast notifications. Follow-ups are evaluated when the app performs its next scan, so the app must be running for scheduled scans. The notification table has no foreign keys to target records so an acknowledged historical notification can remain after an object is deleted; it stores only object type and opaque object ID.

## Verification

Final full suite: 73 passed. Ruff, strict mypy, formatting, lock check, package build, Windows packaging, installer/uninstaller smoke tests, dependency audit, and GitHub synchronization are included in the final completion results.
