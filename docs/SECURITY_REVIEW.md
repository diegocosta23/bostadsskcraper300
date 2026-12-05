# Security and privacy review

## Checked

- Audited the resolved Python environment with `pip-audit` after upgrading pytest from the vulnerable 8.4.2 lock to the 9.x line. The final environment reported no known vulnerabilities; the local proprietary `housing-hunter` package is omitted because it is not published on PyPI.
- Spreadsheet exports prefix formula-leading cells to prevent formula execution. URL hyperlinks are created only for HTTP(S) URLs.
- Application profile data uses Windows DPAPI for the current Windows user. Exact message and recipient approvals are hash-bound and reset on edits.
- Source HTTP is policy-gated and same-origin; no real source integrations are configured. No authentication, CAPTCHA, paywall or anti-bot bypass is implemented.
- Migrations take pre-upgrade SQLite backups; backups use SQLite's online backup API and verify integrity. The test suite also validates a 10,000-row listing sort and asynchronous UI responsiveness.
- Contact deletion removes linked referral notes and events. Candidate deletion removes pasted text, imported listing evidence and now-unused discovered source records. Application deletion removes encrypted profile ciphertext.

## Remaining risks and limitations

- Most manually entered notes, source candidate text, contact business details, listing observations and SQLite backups are not encrypted at rest. The database is local under the user's application data directory; Windows account/device encryption is recommended. Only applicant profile ciphertext receives DPAPI protection.
- Backup retention/deletion policy is not implemented. A deleted record may remain in an older backup until that backup is removed.
- No legal certification or GDPR compliance determination is made here. Retention period, lawful basis, data-subject export/access workflows and incident response need product decisions and legal review before production use.
- No real-world source has been validated or enabled. An approved terms record alone does not establish legal permission; source-specific rights, permitted collection scope, and data retention need current review.
- Scheduler cancellation currently covers the no-network coordinator. Network-backed adapters need cooperative cancellation and shutdown tests before being installed.
- `pip-audit` checks known advisories for the resolved Python packages; it does not review Windows native DLLs, PySide plugins, the installer toolchain or local application code.
