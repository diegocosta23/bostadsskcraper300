# Housing Hunter Phased Plan

This plan follows the product specification and `AGENTS.md`. At each phase boundary: run that phase's relevant tests, run Ruff and mypy, fix failures, review changed files, update docs, report completion and limitations, and create a Git commit only after verification. The user has authorized continuous progression across remaining phases without approval stops.

The MVP consists of Phases 1–7 and 10 (with discovery and source support limited to permitted, approved sources), plus minimal Swedish draft messages. Later phases expand network workflows and distribution polish. No demo records may enter production paths; any performance fixture data must be labelled `DEMO`.

| # | Phase | Definition of Done |
|---|---|---|
| 1 | Analysis and architecture | Documentation only; no feature/implementation code. `docs/ARCHITECTURE.md`, `RISKS.md`, `DB_MODELS.md`, `UI_STRUCTURE.md`, `OPEN_QUESTIONS.md`, `SOURCE_REGISTRY_PROPOSAL.md`, and `REPO_INSPECTION.md` exist; this phased plan is recorded; repository status and constraints reported. Stop for approval. |
| 2 | Skeleton, config, database | Project builds; SQLAlchemy schema and Alembic migration create all required tables; settings load/save; backup works; DB/config tests pass. |
| 3 | UI foundation | App starts; 12-item Swedish navigation; dark blue-accent theme; empty views; settings view edits config; offscreen UI test passes. |
| 4 | Listing model and table | 10,000 explicitly labelled `DEMO` rows sort under 200 ms without UI freeze; all 14 columns; search/filters/context menu; CSV and Excel exports verified. Demo data cannot enter production paths. |
| 5 | Scraping framework | Adapter interface, access method and approval enforcement, rate limiting, timeout/retries/backoff, cache, robots check, source registry; mocked HTTP/HTML fixture tests. No real-site tests. |
| 6 | Sources and discovery | Written per-source legal/technical review before adapter; only approved permitted access methods implemented; source discovery stores unapproved candidates with original URL; manual paste URL/text workflow works. |
| 7 | Listing intelligence | Price/room/contract/queue parsers; tri-state criteria with evidence; scoring and JSON explanations; conservative dedup with uncertain-link handling; Swedish parser fixtures pass; stale default after 7 days is Unverified. |
| 8 | Network intelligence | Contacts, referrals, off-market CRUD, follow-up dates, Swedish templates, draft-only messages, privacy deletion workflow. |
| 9 | Applications | Procedure capture, encrypted minimal applicant profile, Swedish draft generation, exact-recipient/message approval gate tested; no submission without it. |
| 10 | Scheduler, monitoring, notifications | 3-hour Europe/Stockholm schedule only while app runs; startup catch-up if last scan >3h; no overlap; safe shutdown during scan; real event terminal; deduplicated notifications. |
| 11 | QA and security | Full test pass; GDPR/privacy review, dependency audit, performance profile, DB/scan failure recovery, shutdown and deletion verification. |
| 12 | Packaging and docs | PyInstaller one-folder build runs on clean Windows 10/11 x64; Inno Setup installer/uninstaller; user data under `%APPDATA%/HousingHunter`; user guide. |

## Phase delivery status

- **Phase 1 — complete:** architecture, data model, UI structure, source registry proposal, risk register, open questions, and repository inspection are documented under `docs/`.
- **Phase 2 — complete:** project configuration, settings persistence, SQLite models, initial Alembic migration, pre-migration backup, and tests are implemented and verified.
- **Phase 3 — complete:** PySide6 application shell, 12 Swedish navigation destinations, dark blue theme, honest empty states, overview, editable search/ranking settings, and offscreen UI tests are implemented and verified.
- **Phase 4 — complete:** async database-backed listing table, fourteen columns, server-side search/filter/sort/pagination, details and provenance, favorites, and CSV/Excel export. Test data is generated only in disposable databases and labelled `DEMO`. Verification evidence and limitations are in `docs/PHASE4_IMPLEMENTATION.md`.
- **Phase 5 — complete:** explicit source registry review and approval, guarded adapter interface, same-origin HTTP transport, robots enforcement, per-source rate limiting, bounded retry/backoff, response-size limits, and bounded cache with validators. No live sources are configured. Verification evidence and limits are in `docs/PHASE5_IMPLEMENTATION.md`.
- **Phase 6 — complete:** manual-only source discovery inbox, user-provided URL/text capture, candidate classification, original URL provenance, local deletion, and a source registry review view. No search provider or real source is configured. See `docs/PHASE6_IMPLEMENTATION.md`.
- **Phase 7 — complete:** local Swedish parsing/evaluation, provenance-aware manual import, score explanations, conservative duplicate links, and stale downgrading. `46` tests passed; Ruff, mypy, lock check, package build, and diff checks passed. See `docs/PHASE7_IMPLEMENTATION.md`.
- **Phase 8 — complete:** local contact/referral/off-market CRUD, follow-ups, Swedish draft templates, and privacy deletion. Full verification: 48 tests passed; Ruff, mypy, lock check, and build passed. See `docs/PHASE8_IMPLEMENTATION.md`.
- **Phase 9 — complete:** Swedish application drafts, Windows DPAPI profile protection, and exact-recipient/message approval gate. Full verification: 50 tests passed; Ruff, mypy, lock check, and build passed. See `docs/PHASE9_IMPLEMENTATION.md`.
- **Phase 10 — complete:** app-lifetime timer, startup catch-up, run/event persistence, deduplicated adapter-gap notifications, and monitoring UI. Full verification: 53 tests passed; Ruff, mypy, lock check, and build passed. No source-specific adapters are active. See `docs/PHASE10_IMPLEMENTATION.md`.
- **Phase 11 — complete:** privacy/security review, imported-candidate deletion cleanup, and pytest upgrade from vulnerable 8.4.2 to 9.2.0. Full verification: 54 tests passed; Ruff, mypy, lock check, package build, and `pip-audit` passed with no known dependency vulnerabilities. See `docs/SECURITY_REVIEW.md` for limits and remaining privacy decisions.
- **Phase 12 — complete:** PyInstaller one-folder build, per-user-capable Inno Setup installer, Swedish user guide, and packaging/build instructions. Packaged startup/migration and install/uninstall/data-retention smoke tests passed on the current Windows environment; a clean Windows 10/11 VM was not available. See `docs/PACKAGING.md`.
- **Phase 13 — complete:** searchable landlord organization directory with local create/edit/delete, contact-source provenance, input validation, and safe unlinking of retained listings. No external records or migration required. See `docs/PHASE13_IMPLEMENTATION.md`.
- **Phase 14 — complete:** New Opportunities now separates verified, unverified, excluded, and off-market records; listing buckets use async paging and persisted criteria classifications. See `docs/PHASE14_IMPLEMENTATION.md`.
- **Phase 15 — complete:** listing context action creates an application draft, opens the application editor, and selects the draft for review. It does not send or approve it. See `docs/PHASE15_IMPLEMENTATION.md`.
- **Phase 16 — complete:** Upptäcktsmotor has Swedish user-triggered browser-search presets; Housing Hunter neither fetches nor persists third-party search results. The Brave Search API was not integrated because its current terms prohibit storing/caching Search Results, conflicting with candidate storage. See `docs/PHASE16_IMPLEMENTATION.md`.
- **Phase 17 — complete:** Users can edit listing facts and explicitly review each hard criterion and score factor with evidence. Verified, Unverified, and Excluded classifications derive from tri-state hard-criterion results; budget approval requires a verified total cost. Details show persisted score explanations and evidence. See `docs/PHASE17_IMPLEMENTATION.md`.
- **Phase 18 — complete:** Notification categories are configurable; new landlords, off-market tips, referrals, verified apartments, availability changes, failed scans, and due follow-ups create deduplicated local inbox notifications. Submitted applications support a Stockholm-time follow-up date. See `docs/PHASE18_IMPLEMENTATION.md`.
- **Phase 19 — complete:** Listing review now records an explicit allocation method. Only direct application, queue-free expression of interest, first come first served, lottery, or individual landlord selection can pass; queue-points and queue-time methods are rejected. See `docs/PHASE19_IMPLEMENTATION.md`.
- **Phase 20 — complete:** All nine listing workflow statuses can be changed through the listing context menu. Preparing a draft and marking an approved application as manually sent update the listing status coherently. See `docs/PHASE20_IMPLEMENTATION.md`.

## Cross-phase acceptance rules

- Never fabricate listings, landlords, contact information, contract facts, or availability.
- Tri-state hard filters: fail -> Excluded; unknown without fail -> Unverified; all pass -> Verified.
- Income, employment, and credit requirements display for user review but never automatically disqualify.
- All visible listing fields trace to source URL or user entry.
- Never bypass authentication, CAPTCHA, BankID, paywalls, or anti-bot controls; no private Facebook group scraping.
- Automated source collection requires a registered allowed method, current policy notes, and explicit user approval.
- No automatic message sending or application submission without explicit approval of exact content and recipient.
- Unknown total recurring cost cannot pass the budget filter.
- Uncertain duplicates are linked, not merged; all original source records remain.
- User data is stored outside installation directory; credentials are not stored.
