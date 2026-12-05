# Phase 7 — Listing intelligence

## Delivered

- Local-only Swedish text/HTML parsing for rent, rooms, area, Solna/Sundbyberg, contract type, duration and queue statements. Extracted values retain short textual evidence; missing or ambiguous values remain unknown.
- Explicitly confirmed manual import from pasted candidate text into a provenance-linked listing. It never opens or requests a submitted URL. User-supplied content is stored as unverified, and parser observations do not claim independent verification.
- Tri-state hard criteria, versioned scoring explanations, and persistent criterion evaluations.
- Conservative possible-duplicate linking by exact normalized URL or matching address/rooms/area. Links remain `needs_review`; records are never merged.
- Stale verified matches become `unverified` after the configured seven-day default and have no score; the application status is unchanged.
- Alembic migration `e3427d1f6c95` adds match classification/score and `listing_links`.

## Limitations

This phase parses only user-provided text. There is no network retrieval, OCR, natural-language model, total-cost inference, user-editable evidence review screen, or duplicate-review screen yet. Rent alone cannot satisfy the verified monthly budget criterion. The parser is deliberately conservative and Swedish text fixture coverage is synthetic. Source access remains manual pending per-source review and rights verification.

## Verification

Verified locally: `uv run pytest -q` (46 passed), `uv run ruff check .` (passed), `uv run ruff format --check .` (67 files formatted), `uv run mypy src` (39 source files, no issues), `uv lock --check`, and `uv build` (wheel and source distribution). Git diff whitespace check passed. `ListingObservation.observed_at` uses timezone-aware UTC timestamps.
