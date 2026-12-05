# Phase 2 Implementation Record

## Delivered

- Python 3.12 `src/` layout with `uv` dependency management, locked dependencies, a package build, Windows-oriented command entry point, and Ruff/mypy/pytest configuration.
- Validated JSON settings with Solna/Sundbyberg, 12,000 SEK, one-to-two rooms, queue-free preference, three-hour scan interval, seven-day stale period, Stockholm timezone, and configurable weighted score defaults. Settings contain no credentials.
- SQLite SQLAlchemy 2.x schema for sources, landlords, listings, listing-source provenance, observations, tri-state verification/evaluations, score explanations, contacts, referrals, off-market opportunities, applications, search history, scan runs/results, event log, notifications, and settings.
- Alembic initial migration and migration environment that makes and verifies a SQLite online backup before applying a pending revision to an existing database.
- Runtime engine configuration with SQLite foreign-key enforcement and a 5-second busy timeout.
- User data paths via `platformdirs` outside the install directory: on Windows this resolves under the user's roaming application data directory. An optional `--data-dir` supports isolated setup and support.
- A minimal startup command that loads/saves defaults and upgrades the local schema. The PySide6 window and all source integrations remain later-phase work.

## Verification

- `uv sync --python <Codex Python 3.12.14>` — completed; resolved and installed the declared runtime and development dependencies.
- `uv run pytest -q` — **17 passed**.
- `uv run mypy src` — **no issues in 11 source files**.
- `uv run ruff check .` — **passed**.
- `uv run ruff format --check .` — **26 files already formatted**.
- `uv run alembic check` is exercised from the migration test after upgrading a fresh temporary database; no schema drift is reported.
- `uv run housing-hunter --data-dir work\phase2-cli-smoke` — initialized a database on first run and reopened it successfully on subsequent run.
- `uv build` — source distribution and wheel built successfully.

## Limits at this phase gate

- No PySide6 window is wired yet; that belongs to Phase 3.
- No listing ingestion, external source adapter, discovery service, matching workflow, or scheduler is implemented yet.
- Applicant profile ciphertext is a storage field only; encryption/decryption and approval workflow are Phase 9.
- The package build is a developer build, not a Windows installer. Windows packaging and clean-machine verification remain Phase 12.
- GitHub repository synchronization and the phase commit are recorded separately after the verified snapshot is staged.
