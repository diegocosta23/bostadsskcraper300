# Phase 20 — Listing workflow status controls

## Delivered

- Added a repository method to safely set any supported ListingStatus independently of match classification.
- Added an “Ändra arbetsstatus” listing context action with Swedish labels for all nine statuses.
- Creating an application draft changes the listing status to Application prepared. Marking an exactly approved application as manually sent changes it to Applied.
- Deleting the last non-submitted draft restores the listing to Active when its match classification is Verified, otherwise Unverified. Existing submitted applications do not get overwritten by draft deletion.

## Verification

Repository tests cover status updates, invalid status rejection, and the distinction between workflow status and match classification. These passed in the full 73-test run; final Windows packaging and installer smoke evidence is recorded in the completion results.
