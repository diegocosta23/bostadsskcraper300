# Phase 5 — Policy-gated source access framework

## Delivered

- `SourceAdapter` defines a narrow async source boundary. `SourceHttpClient` implements guarded GET for approved official APIs, feeds, and permitted static HTML.
- `SourceRegistry` adds discovered candidates, records access method and dated terms/robots reviews, explicitly approves or disables eligible sources, and lists only complete, approved records. Any terms/robots re-review clears old approval. A live robots block disables that source.
- Source approval requires a method from the allowlist, a reviewer, approval timestamp, terms summary, a separate `terms_allow_automation` decision, and a current recorded permissive robots result. Manual and forbidden methods cannot use the HTTP adapter.
- HTTP targets and redirects are restricted to the exact reviewed origin. Robots rules are fetched and cached; unknown robots failures, blocks, authentication challenges, and CAPTCHA-like responses stop collection. This client never tries to bypass a block.
- Requests have a timeout, response-size ceiling, per-source minimum interval and crawl-delay handling. Only transient transport errors, 429, and selected 5xx responses receive a bounded retry with capped backoff/Retry-After handling. A 401/403 is terminal.
- A bounded in-memory LRU cache observes no-store/private/no-cache directives and uses ETag/Last-Modified validators. Source response bytes are not persisted as raw listing data.
- A database migration adds the explicit automation-permission decision, defaulting existing source records to false.
- Tests use `httpx.MockTransport` with a synthetic fixture marked `DEMO`; no real housing site is requested.

## Verification

- Full suite: 36 tests pass, including source approval, migration, robots allow/deny and persisted disable, same-origin restrictions, CAPTCHA/auth block handling, timeout and Retry-After retries, cache revalidation, response limit, and per-source limiter behavior.
- Ruff lint/format and mypy pass. `uv lock --check` passes. Application CLI help starts successfully.

## Legal and technical limits

- No real site, API, feed, or email provider is configured or tested. No source-specific parser or listing extraction was added; that belongs to later source/intelligence phases.
- The terms decision records a reviewer’s explicit assessment. The program does not establish legal permission. Robots compliance is necessary but not sufficient; written permission and current source-specific legal/technical review may still be required.
- The per-source limiter and response cache are in-memory. Durable scheduling, scan history and startup pacing are deferred to Phase 10. Until then this framework is not connected to a recurring scanner.
- `email_alert` is permitted by the generic policy allowlist, but this HTTP client intentionally excludes it; an email-provider adapter requires its own approved authentication and privacy design.
