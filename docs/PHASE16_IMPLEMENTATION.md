# Phase 16 — Manual source discovery search

## Delivered

- Added Swedish search presets and a custom query field to Upptäcktsmotor.
- The explicit button opens a Google web-search page in the user's browser. The app does not fetch, parse, cache, or persist the results. The user manually chooses a result and pastes its URL/text into the local candidate workflow.
- Added query encoding and empty-query validation.

## Provider decision

The official Brave Search API documentation requires an API key, while its current terms prohibit storing, caching, or creating a database of Search Results except transient storage needed for operation. Housing Hunter's source-candidate workflow stores selected original URLs for user review, so that API is not enabled. The API also grants no rights to third-party page content. The manual browser workflow keeps candidate capture user-driven and honors publisher-specific access restrictions.

## Verification

Automated tests validate Swedish query URL encoding and empty-query rejection. No search request is made by the application during tests or in the browser-opening helper.

## Limits

There is no API-powered search, automatic candidate classification, or extraction of landlords/contact details. Do not treat query results as verified sources or housing offers.
