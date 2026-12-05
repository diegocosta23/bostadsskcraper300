# Initial Source Registry Proposal

Every row below is **discovered / unverified / not approved**. The access method is a conservative proposed baseline, not a verified technical or contractual entitlement. No row may be monitored automatically until its terms, robots policy, official API/feed availability, rate limit, and application/allocation procedure have been reviewed and the user approves the source.

| Candidate | Category | Base URL | Proposed `access_method` | Initial notes / verification needed |
|---|---|---|---|---|
| Blocket housing listings | Marketplace | [blocket.se](https://www.blocket.se/) | `manual` | Current Blocket terms prohibit automated services/systematic use without prior written permission. Manual pasted URL/text only pending written permission or a permitted official interface. Terms date checked: 2026-12-05. |
| Qasa | Private rental platform | [qasa.com](https://qasa.com/) | `manual` | Current Marketplace Terms include scraping/crawling/spidering prohibition. Also many offers are second-hand; verify tenure per record. Manual URL/text only pending an expressly permitted channel. Terms date checked: 2026-12-05. |
| Bostadsstiftelsen Signalisten | Property owner / municipal foundation | [signalisten.se](https://www.signalisten.se/) | `manual` | Owns rental apartments in Solna. Official “Mina sidor” states non-residents apply through Bostadsförmedlingen; this ordinarily conflicts with queue-free requirement. Review any exception per listing; never assume queue-free. |
| Fastighets AB Förvaltaren | Property owner / municipal company | [forvaltaren.se](https://www.forvaltaren.se/) | `manual` | Local Sundbyberg owner. Allocation method must be checked on its official current pages per listing; third-party reports suggest queue use but are not verification. |
| Bostadsförmedlingen i Stockholm | Direct-application rental portal | [bostad.stockholm.se](https://bostad.stockholm.se/) | `manual` | Candidate for discovering direct/exceptional offers only. Queue requirements must be verified per listing; no presumption of eligibility. |
| Housing associations (BRF) owning rental units | Housing associations | No single base URL; add candidate URL individually | `manual` | Include only if the association itself owns rental apartments (`hyresrätter`); exclude member sublets. Candidate must have original URL and user approval before monitoring. |
| Small local/family-owned landlords in Solna/Sundbyberg | Private landlords | No candidates verified yet | `manual` | Discover via permitted public business pages or user-supplied leads. Verify ownership, published business contact, application procedure, and contract type. Never invent entries. |
| Official landlord feeds/APIs | Owner or portal integration | To be identified | `feed` / `official_api` only after review | No feed or API has been identified/approved in Phase 1. Register exact endpoint, terms, credentials policy (no secrets in DB), rate limit, and date before implementation. |
| Search engine discovery provider | Search-engine discovery | To be selected | `manual` | No provider selected. Automated discovery only through a permitted API/feed with terms and quota recorded; otherwise user enters query/result URL manually. |
| Public email vacancy alerts | Owner/portal email alerts | To be identified | `email_alert` only after review | Candidate workflow, not an existing integration. Must use a user-authorized mailbox/interface and allowed alert format; no login bypass or unsolicited mail. |

## Registry state model

- `discovered`: candidate exists with original URL and confidence, but has not passed review.
- `approved`: user explicitly approved automated monitoring after review; only allowed access methods can run.
- `disabled`: paused or rejected; adapter cannot fetch.
- Access methods: `official_api`, `feed`, `email_alert`, `permitted_html`, `manual`, `forbidden`.
- `manual`: user pastes URL/text; the app normalizes only the user-provided content and does not fetch the site automatically.
- `forbidden`: known disallowed or technically restricted. No automated or manual import path that circumvents an explicit access restriction.

The eventual registry should store `robots_checked_at`, `robots_result`, `terms_checked_at`, `terms_summary`, `min_interval_seconds`, `status`, `confidence`, `original_url`, reviewer, and approval time. Review must be refreshed when terms or access mechanisms change.

## Point-in-time review references

- [Blocket user terms](https://www.blocket.se/villkor/villkor-privat/anvandarvillkor) — automated tools/systematic use require prior written permission, per current terms reviewed 2026-12-05.
- [Qasa Marketplace Terms (PDF)](https://qasa-public-production.s3.eu-west-1.amazonaws.com/Qasa.com%20Marketplace%20T%26C%20-%20Master_260408-20260408T094859.pdf) — prohibition on scraping/crawling/spidering, per version retrieved for Phase 1, reviewed 2026-12-05.
- [Signalisten Mina sidor](https://minasidor.signalisten.se/) — current page says non-residents apply for apartments through Bostadsförmedlingen.
- [Förvaltaren official site](https://www.forvaltaren.se/) — official source to inspect for current procedures; allocation was not conclusively established during this planning review.

The checks are screening notes, not legal opinions and not source approvals. No `robots.txt` result is recorded as verified in this proposal; it must be checked and logged before any automated adapter is considered.
