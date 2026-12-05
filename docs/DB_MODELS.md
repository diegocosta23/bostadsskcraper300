# Database Models

Initial SQLite schema proposal using SQLAlchemy 2.x and Alembic. IDs may be UUID strings; timestamps are UTC. Money is stored as integer SEK (or öre, if sub-krona amounts become necessary; choose one convention before migration 0001). Sensitive applicant profile values are encrypted before persistence. Raw personal data and passwords are not stored unnecessarily.

## Tables

| Table | Important fields | Relationships / constraints |
|---|---|---|
| `sources` | `id`, `name`, `category`, `base_url`, `access_method`, `robots_checked_at`, `robots_result`, `terms_checked_at`, `terms_summary`, `min_interval_seconds`, `status`, `confidence`, `original_url`, `created_at`, `updated_at` | One source has many `listing_sources`, scan runs, events. `status` = discovered/approved/disabled. Unique normalized base URL where appropriate. |
| `landlords` | `id`, `name`, `organization_number` (optional), `website`, `business_email`, `business_phone`, `contact_source_url`, `notes`, timestamps | One landlord has many listings and contacts. Avoid collecting personal contact data absent a user-entered purpose. |
| `listings` | `id`, `landlord_id`, `address`, `area`, `base_rent_sek`, `mandatory_charges_sek`, `total_cost_sek`, `total_cost_verified`, `rooms`, `living_area_sqm`, `contract_type`, `duration_type`, `allocation_method`, `availability_date`, `publication_date`, `phone`, `organizational_email`, `queue_requirement`, `application_procedure`, `employment_requirement`, `income_requirement`, `credit_requirement`, workflow `status`, `match_classification`, `match_score`, verification/seen timestamps, `is_favorite`, timestamps | Optional landlord FK. Has many source links, observations, verification history, referrals, applications and possible-duplicate links. `match_classification` (verified/unverified/excluded) is separate from application workflow status. Allocation method is manually reviewed and must use one of the accepted queue-free methods to pass. |
| `listing_sources` | `id`, `listing_id`, `source_id`, `source_record_id`, `original_url`, `normalized_url`, `raw_payload_reference`, `observed_at`, `is_primary` | Many-to-one listing/source. Unique source + normalized URL or source record ID. Retains each original source record even when linked as duplicate. |
| `listing_observations` | `id`, `listing_source_id`, `observed_at`, `field_name`, `old_value`, `new_value`, `evidence_reference` | Change history for price/availability/status; index by source record and time. |
| `listing_links` | `id`, `listing_id`, `possible_duplicate_id`, `pair_key`, `confidence`, `reason`, `status`, `created_at` | Possible duplicates are linked for manual review and never merged automatically. |
| `discovery_candidates` | `id`, `source_id`, `title`, `category`, `classification`, `confidence`, `original_url`, `pasted_text`, `status`, `submitted_at`, `imported_listing_id` | User-submitted source/tip; parser import is explicit and remains unverified. URL is never fetched by discovery. |
| `verification_history` | `id`, `listing_id`, `field_name`, `result`, `evidence_url`, `evidence_text`, `source_id`, `verified_at`, `verified_by` | Result is pass/fail/unknown. Evidence text should be short and public listing-derived; avoid unnecessary personal data. |
| `criterion_evaluations` | `id`, `listing_id`, `criterion_key`, `result`, `reason`, `evidence_reference`, `evaluated_at`, `ruleset_version` | One row per criterion per evaluation; indexed by listing, ruleset, criterion. Snapshot enables explainable decisions. |
| `score_explanations` | `id`, `listing_id`, `ruleset_version`, `total_points`, `factor_points_json`, `reasons_json`, `calculated_at` | Factor points/reasons stored as JSON; unknown does not count as a pass. |
| `contacts` | `id`, `name`, `organization`, `relationship_category`, `business_contact_json`, `personal_contact_encrypted`, `contact_source`, `website`, `notes`, `last_contact_at`, `follow_up_at`, `relationship_status`, timestamps | Business and personal contact data separated. Deletion workflow handles linked data according to retention rules. |
| `referrals` | `id`, `contact_id`, `listing_id`, `off_market_opportunity_id`, `tip_received_at`, `status`, `produced_opportunity`, `notes`, timestamps | Tip source/contact and resulting opportunity retained; exactly one target may be set unless referral is general. |
| `referral_events` | `id`, `referral_id`, `occurred_at`, `event_type`, `notes`, `next_follow_up_at` | Follow-up history; cascade policy to be finalized with data deletion behavior. |
| `off_market_opportunities` | `id`, `source_contact_id`, `referral_id`, `location`, `expected_availability`, `estimated_rent_sek`, `rooms`, `contract_type`, `verification_status`, `evidence_notes`, timestamps | Always marked off-market and visually distinct from public listings. No inferred availability. |
| `applications` | `id`, `listing_id`, `status`, `procedure_snapshot_json`, `requirements_snapshot_json`, `draft_text`, `applicant_profile_ciphertext`, `approval_recipient_hash`, `approved_at`, `submitted_at`, `follow_up_at`, `created_at`, `updated_at` | Draft/review/approved/submitted states. A DB/service invariant rejects transition to submitted without explicit approval record for recipient and final text. Follow-up date is optional and indexed. |
| `search_history` | `id`, `query`, `filters_json`, `started_at`, `finished_at`, `result_count`, `source_ids_json` | Search parameters and result counts; exclude sensitive search content. |
| `scan_runs` | `id`, `started_at`, `finished_at`, `status`, `trigger`, `sources_checked`, `ads_found`, `verified_count`, `unverified_count`, `excluded_count`, `duplicate_links`, `failures`, `duration_ms` | Has many source-level events/results. Status represents real execution. |
| `scan_source_results` | `id`, `scan_run_id`, `source_id`, `status`, `started_at`, `finished_at`, `response_ms`, `items_found`, `items_failed`, `error_code`, `error_summary` | One record per source per scan; no secrets or unbounded response body stored. |
| `event_log` | `id`, `occurred_at`, `level`, `event_type`, `scan_run_id`, `source_id`, `message`, `context_json` | Structured source of actual terminal events. Sensitive fields are redacted. Index by time, level, scan. |
| `notifications` | `id`, `notification_type`, `object_type`, `object_id`, `dedupe_key`, `created_at`, `read_at`, `settings_snapshot_json` | Unique `dedupe_key` per relevant event to suppress repeated alerts. |
| `settings` | `key`, `value_json`, `updated_at`, `schema_version` | App settings only; no passwords. Criteria and score weights configurable. |

## Indexes and uniqueness

- Listings: `(status, area)`, `(base_rent_sek)`, `(last_verified_at)`, `(publication_date)`, `(rooms)`, `(landlord_id)`.
- Source records: unique `(source_id, normalized_url)` when URL is present; index `(listing_id)` and `(observed_at)`.
- Verification: `(listing_id, field_name, verified_at DESC)`.
- Sources: `(status, category, access_method)`; unique normalized base URL where safe.
- Scan runs/results: `(started_at DESC)`, `(scan_run_id, source_id)` unique.
- Contacts/follow-ups: `(follow_up_at)`, `(relationship_category, relationship_status)`.
- Notifications: unique `(dedupe_key)`, `(read_at, created_at DESC)`.

## Tri-state representation and JSON use

Use constrained text enums or SQLAlchemy enums for `pass`, `fail`, and `unknown`. Core criteria must have evidence references and reason strings. JSON is appropriate for versioned score factors and immutable application snapshots; it is not a substitute for indexed fields such as area, rent, status, rooms, or verification result.

## Transactions, migrations, backup, deletion

Each scan persists a run, per-source result, listing changes, and terminal events in bounded transactions so a failed source does not erase successful results. Alembic migrations back up the DB before applying a revision; restore instructions and backup retention are documented. Foreign-key behavior and deletion cascades must be deliberate: contact removal should scrub personal fields and preserve non-personal aggregate/referral facts only if lawful and useful. Provide user-facing deletion of contacts, applicant profiles, and associated drafts. Never persist credentials or BankID secrets.
