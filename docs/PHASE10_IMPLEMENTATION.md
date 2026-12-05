# Phase 10 — Scheduler, monitoring, and notifications

## Delivered

- Application-lifetime Qt timer uses the configured interval (three hours by default) and runs scan coordination outside the UI thread.
- Startup catch-up runs when no finished scan exists or the last run is older than the configured interval.
- A single-worker scheduler rejects overlaps and stops its timer/worker before the database engine is disposed.
- Every scan stores a `ScanRun` terminal status and a terminal `EventLog` entry. Source-level results state exactly when an approved source lacks an installed source-specific adapter.
- Adapter gaps create a deduplicated local notification per source; notifications can be acknowledged. The Swedish monitoring view displays scans, events and notifications and supports a manual run.

## Limitations

No source-specific adapters or approved real sources are installed. Consequently, a run with no eligible sources ends as `no_sources`; approved candidates without an adapter are explicitly marked `adapter_unavailable`. The application makes no requests and produces no listing hits or success fiction. Production collection requires source-specific parsing, acceptance tests with mocked transport and permission review. Scheduler and shutdown coverage currently exercises the instant no-network coordinator; networked cancellation will need cooperative cancellation once adapters exist.

## Verification

Verified locally: `uv run pytest -q` (53 passed), `uv run ruff check .` (passed), `uv run ruff format --check .` (86 files formatted), `uv run mypy src` (52 source files, no issues), `uv lock --check`, and `uv build` (wheel and source distribution). Tests cover terminal run/event persistence, startup catch-up, missing-adapter reporting, notification deduplication/acknowledgement, non-overlap, and UI wiring.
