# Phase 19 — Explicit allocation-method review

## Delivered

- Added nullable listing field allocation_method through Alembic migration 82d3a6f4b901.
- Added a Swedish selector for the five accepted queue-free allocation methods: direct application, expression of interest without queue points, first come first served, lottery, and individual landlord selection.
- Added a hard tri-state criterion with evidence for allocation method. A Pass requires a known accepted method. Queue-points, queue-time, other, and unknown methods cannot be marked Pass.
- An accepted method cannot be marked Fail under this criterion; unsupported known methods can be marked Fail, and missing information remains Unknown.
- Classification remains conservative: each hard criterion, including allocation method, must pass before a listing is Verified.

## Limitations

Method classification is user-entered and evidence-backed; the application does not infer a method from source text. Automatic parsing remains disabled for unapproved sources.

## Verification

Full listing-review tests, including rejection of queue points as an accepted method, passed as part of the 73-test suite. Static, package, and Windows installer checks are recorded in the final completion results.
