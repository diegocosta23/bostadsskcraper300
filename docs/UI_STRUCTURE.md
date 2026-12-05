# UI Structure

## Window and navigation

One main PySide6 `QMainWindow` with a persistent left navigation rail, central stacked pages, global scan/status footer, and optional dockable event terminal. All user-visible labels and messages are Swedish; internal code and logs are English.

| Navigation label | Main view | Key components |
|---|---|---|
| Översikt | Dashboard | Search health cards, last/next scan, summary counts, newest verified opportunities, latest real events |
| Alla annonser | Listing workspace | Verified / Unverified / Excluded / Off-market tabs, table, filters, details panel, provenance |
| Nya möjligheter | New records | Newly discovered listings and landlords, dedup/link review, notification state |
| Upptäcktsmotor | Source discovery | Manual-only URL/text candidate input, user classification, optional confidence, original URL, candidate review and deletion |
| Nätverk | Network overview | Referral pipeline and upcoming follow-ups |
| Hyresvärdar | Landlord directory | Organization profile, public contact provenance, related sources and listings |
| Kontakter | Contact manager | Personal/business data distinction, category, relationship state, notes, last/next contact, delete action |
| Referenser | Referrals | Tip source, linked listing/off-market opportunity, history, status and outcome |
| Ansökningar | Application workspace | Procedure/requirements snapshot, draft editor, recipient confirmation, explicit approval state |
| Källor | Source registry | Category, access method, terms/robots review, minimum interval, discovered/approved/disabled state, last result |
| Händelselogg | Monitoring terminal | Structured real events, source, task, counts, errors, response time, timestamps; filter/export |
| Inställningar | Settings | Area, budget, room range, contract/duration/queue, scan cadence, notification preferences, data retention/export/delete |

## Listing workspace

Use Qt model/view (`QTableView` + `QAbstractTableModel`), not one widget per cell. Query bounded pages from SQLite on a worker thread so large datasets do not load into the UI at once or freeze it. The implemented listing workspace includes text search, area and status filters, sorting, paging, read-only details, original-source links, favorite toggling, and CSV/Excel export. Required table columns, in spec order: Hyra, Område, Adress, Rum, Yta, Uthyrningsform, Hyresvärd, Telefon, E-post, Publiceringsdatum, Kötid, Ansökningsstatus, Originalannons, Senast kontrollerad. Default ordering is lowest rent, while unknown total costs are visually marked unverified and are not presented as verified under-budget results. Verified/Unverified/Excluded classification tabs, scoring, and application preparation depend on later phases.

Support column sorting/resizing, global text search, field filters, row selection, context actions (open original, details, favorite, prepare application), and CSV/Excel export. Each detail pane exposes source links and evidence for each criterion and score factor. Stale ads not re-seen for the configurable default of seven days move to Unverified, not silently shown as current.

## Core widgets and dialogs

- Navigation rail and status footer with current scan state.
- Scan control/status panel and monitoring terminal fed by structured events.
- Filter/search bar and results tabs.
- Listing detail/provenance panel with criterion evidence and score explanation.
- Source review dialog showing access method and outstanding policy checks before approval.
- Contact/referral editor with personal vs business fields separated.
- Application draft editor with explicit recipient and final-message review.
- Settings form with validation and reset-to-default action.
- Data export/delete and backup/restore dialogs.

## Threading and accessibility

All network and long-running DB work occurs in a QThread worker. Workers emit typed signals; only the GUI thread updates widgets and Qt models. Show progress and cancellation state, disable conflicting scan actions, and keep the interface responsive on errors. Provide keyboard navigation, visible focus, accessible names, readable contrast, and a text alternative to color-coded status. UI tests run offscreen with pytest-qt and mocked repositories/services.
