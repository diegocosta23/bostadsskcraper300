# Phase 14 — Opportunity review workspace

## Delivered

- Replaced the New Opportunities placeholder with four tabs: verified listings, unverified listings, excluded listings, and off-market tips.
- Listing tabs filter in SQLite by the persisted tri-state match classification and reuse the asynchronous paged Qt model, sorting, and listing details.
- Off-market tips are a separate read-only table from the local network repository. They are never represented as public listings or included in listing criteria counts.
- Empty states remain grounded in the local database. No source requests or sample production records are created.

## Verification

Automated coverage checks all three classification filters, invalid classification rejection, tab separation, off-market visibility, and UI responsiveness through the shared asynchronous listing model. Full suite and static checks are recorded with the Phase 14 commit.

## Limits

No automatic listing source is approved or installed. A verified classification therefore requires existing persisted criterion evidence; manual parser imports remain unverified. Off-market records are user-entered and also require user verification.
