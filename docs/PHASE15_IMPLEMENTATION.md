# Phase 15 — Listing-to-application workflow

## Delivered

- Enabled the listing context-menu action when the application repository is connected.
- Selecting an ad creates a draft from its stored facts, opens Ansökningar, selects the new record, and loads it in the editor.
- The action does not choose a recipient, approve content, send a message, or submit an application. Existing exact-recipient and exact-content approval gates remain unchanged.

## Verification

The offscreen integration test exercises the listing-to-application path and verifies that the draft is selected and remains unapproved. Full suite and static checks are recorded in the associated commit.

## Limits

User profile data and recipient must still be entered and reviewed. No external messaging or submission integration is enabled.
