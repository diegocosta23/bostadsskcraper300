# Phase 9 — Applications

## Delivered

- Application workflow creates Swedish editable drafts from listing facts and snapshots the listing's application procedure and user-reviewed requirements.
- Applicant profile bytes can be encrypted and decrypted with Windows DPAPI for the current Windows user. No credentials or external encryption keys are stored.
- Approval is an explicit user action bound to the exact recipient and message using SHA-256. Any draft edit clears prior approval.
- Marking a submission requires status `approved`, an unchanged exact recipient, unchanged exact message, and a matching approval digest. No network submission or auto-send code exists.
- UI lists drafts, supports selection/editing, exact-content approval, and local deletion. The approval dialog states that it does not send anything.

## Limitations

DPAPI profile encryption is Windows-only and user-bound; data is not portable across Windows accounts/devices. The current UI does not collect applicant profile fields. There is deliberately no email sender or automated submission implementation; `mark_submitted` records an externally completed action only after the invariant is satisfied.

## Verification

Verified locally on Windows: `uv run pytest -q` (50 passed), `uv run ruff check .` (passed), `uv run ruff format --check .` (79 files formatted), `uv run mypy src` (47 source files, no issues), `uv lock --check`, and `uv build` (wheel and source distribution). Tests cover DPAPI round-trip, rejection without explicit confirmation, changed-recipient/message rejection, and the navigation page.
