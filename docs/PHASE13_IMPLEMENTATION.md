# Phase 13 — Landlord directory

## Delivered

- Replaced the Hyresvärdar placeholder with a searchable local organization directory for verified landlord details.
- Added create, edit, view, and delete operations for name, organization number, public business email/phone, website, contact-source URL, and notes. URLs must use HTTP(S) and cannot include embedded credentials; email input is validated.
- The directory displays linked listing counts and keeps listing records when a landlord is deleted, unlinking them through the existing foreign-key rule.
- The UI explicitly asks users to enter the source where contact information was verified. Adding or opening a directory entry does not fetch the website.
- Wired the directory into normal application startup. No fake production entries or migration were needed.

## Verification

Repository CRUD, input validation, linked-listing preservation, and offscreen UI search/provenance coverage are included in the product test suite.

## Limits

The register is user-populated. No landlord search provider, directory import, or source-specific adapter has been approved or enabled. The app does not claim that manually entered organizations own rental housing until the user verifies that fact.
