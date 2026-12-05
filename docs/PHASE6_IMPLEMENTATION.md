# Phase 6 — Manual source discovery

## Delivered

- The Upptäcktsmotor page captures user-submitted source URLs, pasted text, category, classification, and optional user-rated confidence. URL-only, text-only, or combined candidates are supported.
- It now offers Swedish query presets that open an ordinary web search in the user's browser only after a click. The app does not read or persist search results; the user selects a page and adds its URL/text manually.
- Candidate records retain the original submitted URL and pasted text locally with a `pending_review` state. A URL creates a linked source-registry row with `access_method=manual` and `status=discovered`; text-only tips do not invent a URL or source record.
- No submitted candidate URL is opened or fetched, and no search API/provider is configured. The source registry page shows access method, terms summary/review decision, robots result, and approval state. It has a manual refresh action.
- Candidate deletion removes its pasted text and deletes its linked discovered source when that source has no other persisted use.
- An Alembic migration adds the candidate table and index.

## Verification

- Discovery repository tests verify original URL preservation, manual-only source status, text-only capture, validation, and local deletion.
- UI integration verifies the discovery and source registry pages against a migrated temporary database.
- Full test suite, Ruff, mypy, and migration checks are run at the Phase 6 boundary.

## Limits

- No web search API/provider is configured, so discovery remains manual. Browser search results are not imported automatically. No landlord/contact facts are inferred or fetched.
- Candidate text is an inbox item for later review and parser work; it does not yet create a normalized rental listing. Listing field parsing and evidence classification are Phase 7.
- No source has been promoted or approved for automated monitoring.
