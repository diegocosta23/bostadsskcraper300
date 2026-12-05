# Housing Hunter Architecture

## Status and scope

This document began as the Phase 1 proposal based on `HOUSING_HUNTER_SPEC.md` and `AGENTS.md`. The project now includes the Windows/PySide6 foundation, SQLite persistence, listing and network workflows, local notifications, application follow-ups, packaging, and policy-gated source transport. The architecture below records the current module boundaries and deliberate limits on source acquisition.

## Product invariants

- The application is a Windows desktop product built with Python 3.12 and PySide6.
- Persistent user data uses SQLite and SQLAlchemy 2.x, with Alembic migrations.
- Swedish UI labels and user-facing message templates; English code, comments, docs, and logs.
- Every extracted value keeps provenance: source URL or user entry, capture/verification time, and evidence when a criterion is classified.
- Hard criteria use `pass | fail | unknown`. Any failed hard criterion goes to Excluded; any unknown with no failure goes to Unverified; only all-pass records are Verified matches.
- A Verified match requires an explicitly reviewed queue-free allocation method: direct application, queue-free expression of interest, first come first served, lottery, or individual landlord selection. Queue points and queue time cannot pass.
- Never infer availability, contract form, queue status, rent extras, or contact details. Unknown is never a pass.
- Automated collection only uses a source explicitly approved by the user and an allowed access method. Never bypass authentication, CAPTCHA, paywalls, BankID, or anti-bot controls.
- Contact messages and applications are drafts until the user has reviewed and explicitly approved both recipient and content. No mass unsolicited messages.
- No passwords or BankID credentials. Applicant profile fields are encrypted at rest using Windows DPAPI or a reviewed keyring integration; deletion is supported.
- Scanning is limited to one run at a time, only while the UI is open, and never blocks the UI thread.
- Notification categories are configurable and deduplicated in the local inbox. No email, SMS, push, or Windows toast is sent.

## Proposed repository layout

```text
src/housing_hunter/
  main.py                 QApplication startup and composition root
  config/                 Typed settings, validation, persistence
  core/                   Domain types, enums, policies, structured errors
  database/               SQLAlchemy models, migrations integration, repositories
  services/               Use cases and orchestration
  sources/                Source registry, policy checks, adapter protocol, adapters
  discovery/              Candidate discovery and user approval workflow
  intelligence/           Parsing, tri-state criteria, scoring, stale checks, dedup
  network/                 Contacts, referrals, off-market records, follow-ups
  applications/            Requirements snapshots, draft templates, approval gate
  scheduler/               Three-hour scheduler, scan lock, stop/shutdown coordination
  notifications/           Preference-gated inbox and due application reminders
  landlords/               Local organization directory and contact provenance
  logging/                 JSON-lines event model and handlers
  ui/
    windows/                Main window and dialogs
    views/                  Dashboard, listings, sources, contacts, etc.
    models/                 Qt model/view adapters and proxies
    widgets/                Navigation, terminal, filters, details panels
  utils/                   Clock, URL normalization, filesystem paths
migrations/                Alembic revisions
tests/                      Offline unit/integration tests and fixtures
docs/                       Product and developer documentation
scripts/                    Local development/package commands
```

## Layers and dependency direction

```text
PySide6 views and Qt models
              │ signals / view models
              ▼
Services (use cases, validation, scan orchestration)
       │                         │
       ▼                         ▼
Repositories                Source adapter ports
       │                         │
       ▼                         ▼
SQLAlchemy / SQLite       HTTPX, permitted feeds/APIs,
                          optional approved HTML parsing
```

UI code calls services and displays results; it does not contain matching rules, issue SQL, or call websites directly. Services depend on domain interfaces and repositories. SQLAlchemy implementations and external source adapters sit at the boundary. Domain/core modules do not import PySide6, HTTPX, or concrete database modules. This keeps policy logic testable without a GUI, database, or network.

## Source adapter contract

The project implements a `SourceAdapter` protocol, SQL-backed `SourceRegistry`, eligibility policy, and bounded HTTP client. A source must be explicitly approved, use an allowed method, have a reviewer and approval timestamp, have a dated terms summary that explicitly permits automation, and have a permissive robots review before an adapter can fetch. Reviewing terms or robots revokes prior approval; a live robots block disables the source. `manual` sources accept user-pasted URL/text and never trigger an automated fetch. `forbidden` sources cannot be scheduled. The HTTP client is restricted to the reviewed origin, follows only same-origin redirects, enforces robots rules, applies per-source minimum intervals, retries only bounded transient failures, and caps response size. It uses a bounded in-memory cache with ETag/Last-Modified revalidation. It does not interpret source terms as legal advice; a public or robots-allowed page alone is not permission to automate. No housing source adapter is shipped or enabled. Discovery opens user-triggered browser searches; the app neither reads nor stores search-provider results.

Initial HTTP stack: HTTPX plus BeautifulSoup or selectolax for permitted static content and official APIs/feeds. Playwright is an optional extra, only for an explicitly approved source whose permitted interface requires JavaScript rendering. A public page is not by itself permission to automate access. Parser fixtures are saved/mocked; tests never contact housing websites.

## Scan and data flow

1. A scheduler or user action requests a scan; a single-flight lock rejects overlap.
2. The scan service selects enabled sources with status `approved` and an allowed `access_method`; source-specific limits and policy review are checked.
3. If an approved source has no installed adapter, the run records the adapter gap and zero search results rather than inventing observations.
4. Parsers normalize supported fields and attach source/evidence references. Missing or ambiguous fields remain unknown.
5. Services classify contract, duration, queue, location, room count, total-cost completeness, and other hard criteria as tri-state.
6. URL/address/landlord/attribute dedup links uncertain pairs without merging raw source records.
7. All-pass records become Verified; no-fail records with unknown criteria become Unverified; any-fail records are retained under Excluded with reasons.
8. Explainable weighted score stores factor points and reasons as JSON; unknown factors do not earn pass points.
9. Manual availability changes and due application reminders are stored locally. Notification preferences gate each supported category, and stable deduplication keys suppress repeats.
10. Qt signals deliver incremental status and final results to the UI. On shutdown the scheduler stops starting scans, requests cancellation, waits for bounded network calls, records a safe final state, and then closes the DB session.

## Threading and lifecycle

Use a QThread worker for long scans, with immutable/serializable request and result objects and Qt signals for events. The worker runs `asyncio.run()` inside its own thread for concurrent permitted I/O; no event loop is placed in the GUI thread. Database sessions are created and disposed within worker/use-case scope, not shared across threads. Cancellation is cooperative between source requests and parsing steps. Per-request timeouts bound shutdown. GUI widgets are mutated only on the GUI thread. On startup, if the last scan is older than three hours, queue a scan after the UI is ready. A scheduler/QTimer or APScheduler may implement the clock, but both must use Europe/Stockholm scheduling rules and the same single-flight lock.

## Configuration and storage

Use `platformdirs` to resolve `%APPDATA%/HousingHunter` for SQLite DB, JSONL logs, configuration, and backups; never store user data in the install directory. Settings are validated and saved through a service. Include a backup before each schema migration and a documented restore flow. Store times as UTC instants and render in Europe/Stockholm. Money uses integer SEK/öre with a single documented unit, never binary floating point. No credentials in configuration.

## External dependencies

| Package/tool | Role | Decision |
|---|---|---|
| Python 3.12, `uv` | Runtime and reproducible environment | Adopted by `AGENTS.md`; verify availability in the build environment |
| PySide6, pytest-qt | UI and offscreen UI tests | Adopted |
| SQLAlchemy 2.x, Alembic | Persistence and migrations | Adopted |
| HTTPX, BeautifulSoup or selectolax | Permitted network sources and parsing | Adopted; choose one HTML parser in Phase 2 |
| Playwright | Approved JavaScript-rendered sources only | Optional extra, not a baseline dependency |
| APScheduler or QTimer | Three-hour scheduling | Open implementation choice; one clock plus single-flight lock |
| Ruff, mypy, pytest | Static checks and tests | Adopted; mypy strict on core, intelligence, database |
| openpyxl | Excel export | Adopted |
| Jinja2 | Swedish draft templates | Adopted; no external LLM calls |
| platformdirs | App data location | Adopted |
| PyInstaller, Inno Setup | Windows packaging | Phase 12 |

## Quality and change policy

Keep adapters independently disableable, require fixture coverage for parsers, and add migrations instead of silently changing a user database. No broad exception swallowing: structured errors carry source ID, scan ID, operation, and retryability without logging sensitive personal content. Each phase has a Definition of Done in `docs/PLAN.md`; continue across phase boundaries when the user has asked for uninterrupted implementation.
