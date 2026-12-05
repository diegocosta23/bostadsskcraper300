# Phase 8 — Network intelligence

## Delivered

- Local CRUD for contacts, referrals, and off-market opportunities, including evidence notes and follow-up dates/events.
- Swedish draft-only landlord introduction and referral thank-you templates. The UI displays drafts and has no sending action.
- Network workspace with tabs for contacts, referrals, and off-market opportunities; contacts and opportunities remain clearly distinguished from verified public listings.
- Contact deletion erases the contact, its linked referral notes and follow-up events. Any opportunity's contact reference is detached by its FK policy.
- Contact follow-up dates use UTC-aware timestamps and due-contact lookup tolerates SQLite's naive datetime round-trip.

## Limitations

Contact and opportunity edit flows are intentionally small; personal fields are not collected in the current UI. The encrypted applicant profile is reserved for Phase 9. Referral target updates to an existing public listing can be added from the listing workflow later. The UI only offers draft display; it does not send email or messages.

## Verification

Verified locally: `uv run pytest -q` (48 passed), `uv run ruff check .` (passed), `uv run ruff format --check .` (73 files formatted), `uv run mypy src` (43 source files, no issues), `uv lock --check`, and `uv build` (wheel and source distribution).
