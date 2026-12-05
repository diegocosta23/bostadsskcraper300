# Phase 17 — Manual evidence review and explainable scoring

## Delivered

- Added a listing review service that saves user-entered facts, tri-state criterion evaluations, evidence notes, verification history, observations, and versioned score explanations in a single transaction.
- Added a Swedish review dialog for listing facts and all hard and score criteria.
- Enforced that a criterion marked Pass is consistent with configured search requirements. Budget Pass requires a verified total monthly cost within budget; where base rent and known mandatory charges are supplied, the total must equal their sum.
- Classification follows hard criteria: any Fail is Excluded; all Pass is Verified; otherwise it is Unverified. Income, employment, and credit requirements are displayed for the user's review and do not determine classification.
- Listing details expose persisted score factor points, rationale, and reviewed criterion evidence.
- First transition into Verified creates a deduplicated local notification.

## Verification

Full suite: 68 passed. Ruff lint and format checks, strict mypy over 58 source files, `uv lock --check`, and source/wheel build passed. `pip-audit` found no known vulnerable dependencies; the local `housing-hunter` package is unpublished and therefore could not be looked up on PyPI.

PyInstaller one-folder packaging and Inno Setup compilation passed on Windows 10 x64. The packaged app created its database and settings in an isolated data directory. A silent install/start/uninstall smoke test passed, including preservation of user data. A clean Windows 10/11 VM was not available.

## Limitations

All review facts are entered by the user; no claim of external verification is made. Evidence text is a local note and may contain a source URL. Automated listing sources remain disabled unless separately approved and lawful. The application cannot determine whether user-entered evidence is authentic.
