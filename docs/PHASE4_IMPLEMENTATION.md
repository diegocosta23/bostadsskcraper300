# Phase 4 — Listing workspace

## Delivered

- A SQLAlchemy listing repository performs search, area/status filtering, sorting, counting, and bounded pagination in SQLite. The table loads one 200-row page at a time through `QThreadPool`; stale results are discarded when a newer query is requested.
- The Swedish table provides the 14 specified columns, numeric rent ordering, visible unknown-cost wording, row details with source URL, original-announcement opening, and favorite toggling. The application-preparation context action is visibly disabled until the later application phase.
- CSV and Excel export every record matching the active filters. Both formats contain the same 14 headers. CSV uses UTF-8 with BOM; Excel has a frozen header, autofilter, readable widths, and clickable HTTP(S) source links. Spreadsheet-leading formula characters are neutralized.
- Export runs on a worker thread. Production startup wires the listing repository to the migrated user database and does not create seed records.
- Tests create 10,000 performance rows only in temporary test databases. Each fixture is labelled `DEMO`; no demo data path is included in application startup.

## Verification

- 25 tests pass, including search/filter/page/favorite/provenance, asynchronous responsiveness, 10,000-row rent sorting under the 200 ms threshold, and CSV/Excel round trips.
- Ruff lint and format checks pass; mypy passes; `uv lock --check` passes; `uv build` creates an sdist and wheel; `git diff --check` is clean.

## Scope and limitations

- The workspace lists records already stored locally. No source collection, website scraping, availability refresh, verified-match classification, scoring, or stale-ad transition is enabled in this phase.
- The requested Verified, Unverified, Excluded, and Off-market tabs depend on the intelligence and network phases. Current status filtering is by the stored application status.
- Source integrations remain governed by the policy review in `docs/RISKS.md`; this phase makes no network requests.
