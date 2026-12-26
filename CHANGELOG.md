# Changelog

## 2026-11-28 — Autonomous campaign engine

### Added
- `Autonomous` tab inside the existing application with `AUTONOMOUS CAMPAIGN SETTINGS` and a central `START AUTONOMOUS CAMPAIGN` button.
- `autonomous_campaign.py` with additive settings/runs/decisions/results tables, verified-only content generation, variations, validation statuses, automatic approval gates, group selection, queue creation, official Meta adapter, retry handling, restart recovery and reports.
- `AUTONOMOUS_CAMPAIGN_GUIDE.md` covering settings, validation rules, destination classification and official Meta integration setup.
- `tests\test_autonomous_campaign.py` with 12 regression tests.
- Pre-change backup: `backups\autonomous_20261128_033717`.

### Changed
- `ruffy_campaign_manager.py` now migrates and refreshes autonomous data on startup and exposes pause/resume/stop/report controls on the live dashboard.
- Documented suite increased from 62 to 74 tests.
- README and installation documentation describe autonomous behavior and the distinction between authorized API publishing and assisted publication.

### Safety
- Autonomous mode and authorized automatic publishing remain OFF by default.
- No fabricated vacancies, employers, salaries, licences, guarantees or success stories are generated or approved.
- No deprecated Facebook permission, assumed group-membership API right, cookie, password, OTP or CAPTCHA bypass was added.
- Destinations without explicit API authorization remain pending assisted publication; no browser submission is automated.

## 2026-11-28 — One-click campaign creation and execution

### Added
- `Create & execute` tab integrated into the existing application, notebook and database.
- `one_click_campaign.py` with additive migrations, verified-only instruction parsing, content/variation generation, campaign save/reopen, eligibility evaluation, queue building, explicit outcomes, restart recovery and reports.
- Group configuration for all eligible, selected, recruitment-friendly and manually approved groups, plus exclusions with reasons, posting limits and spacing.
- Assisted execution controls for start, pause, resume, stop, skip, retry, result confirmation, history and report generation.
- `tests\test_one_click_campaign.py` with 11 regression tests.
- Pre-change backup: `backups\oneclick_20261128_022721`.

### Changed
- `ruffy_campaign_manager.py` now registers the new tab, refreshes its data on startup and blocks deletion of campaigns linked to one-click records.
- `README.md`, `README.txt`, `INSTALLATION_GUIDE.md`, `TEST_REPORT.md`, `SYSTEM_STATUS.md`, `SECURITY_AUDIT.md` and `TEST_DATA.md` document the new workflow and limits.
- Documented suite increased from 51 to 62 tests.

### Fixed
- Removed `"Genuine"` wording from the success-story strategy description, applicant-story fallback and headline enhancement; content now says `verified` only where a verified source is supplied, otherwise `Recruitment information`.

### Data safety
- No existing group, campaign, activity, manual-publisher or Brave profile data was deleted.
- The migration is additive and idempotent. Interrupted running campaigns are paused on restart, and opened-but-unconfirmed groups require review.
- No automatic Facebook submission, password, cookie, OTP, CAPTCHA or private-data scraping was added.

## 2026-11-27 — Full system audit and repair

### Added
- `README.md`, `SECURITY_AUDIT.md`, `SYSTEM_STATUS.md` and `TEST_DATA.md` with verified status, limitations and synthetic-data records.
- Ten regression tests for import filtering, permission negation, bounded JSON work, atomic rollback, media validation, filename collision, explicit outcomes, note preservation and metric clamping.
- One-click `Load example` action in Manual publisher containing the supplied Saudi Arabia enquiry template with confirmation and no-guarantee warnings.
- One regression test confirming the example post contains the WhatsApp link and safe enquiry wording.
- Regression tests for mislabelled Desktop images and GIF/BMP poster support.

### Changed
- `TEST_REPORT.md` updated to 51 passing tests plus smoke-check and blocked-test records.
- `INSTALLATION_GUIDE.md` updated to expect 51 tests and reference the pre-audit backup.

### Fixed
- Facebook import no longer treats notifications/feed/activity files as group sources.
- Permission text such as "not allowed" and "not approved" is no longer classified as allowed.
- JSON recursion/nodes and nested ZIP entry/byte budgets are bounded; declared ZIP sizes are enforced.
- Imports commit atomically and roll back on failure instead of leaving partial batches.
- CSV exports escape formula-like cells.
- Campaign save updates the selected campaign instead of creating duplicates.
- Group and campaign deletion checks dependent records before changing data.
- Stale combobox values are cleared after add/delete/import/refresh.
- Group edits report duplicate URLs without leaving an open transaction.
- Brave launch paths revalidate stored Facebook group URLs.
- Media paths are contained under the asset root, suffixes are rechecked, headers are validated and same-second filenames no longer collide.
- Manual publication outcomes must be explicit; blank content-engine notes preserve existing notes; metrics are clamped.
- Manual publisher no longer clears hidden group associations when saving while a group filter is active.
- Manual poster picker now opens in the Desktop folder and uses separate image filters instead of one combined wildcard pattern.
- Manual poster validation detects the real image type from file contents, stores the correct extension and accepts GIF/BMP files.

### Data safety
- Source, docs, tests, database, draft and assets backed up to `backups\audit_20261127_121616` before repairs.
- Existing 78 imported group rows were preserved; no destructive cleanup was performed.
- No credentials, cookies, tokens, OTPs or external AI/WhatsApp integrations were added.

## 2026-11-27 — Manual Campaign Publisher

### Added
- `manual_publisher.py` with additive manual campaign, group-selection and publication-history tables.
- Dedicated `Manual publisher` tab for user-supplied post text, edited copy, original-copy preservation and local drafts.
- Poster upload, inline preview where supported, open-in-default-viewer fallback and safe reuse of previously uploaded posters.
- Group filtering by category/relevance, prohibited-group exclusion, explicit selected groups and unknown-permission labelling.
- Six deterministic local enhancement actions that improve formatting/clarity without inventing vacancy facts or overwriting originals.
- Exact-text campaign preview, approved-status gate, assisted Brave preparation, recorded publication outcomes and real metrics.
- Eight new unit tests for pasted text, save/reopen, local draft recovery, groups, enhancement preservation, poster persistence and human-confirmed outcomes.

### Data safety
- Source files and database backed up to `backups\manual_20261127_102652` before changes.
- No automatic posting, credentials, cookies, CAPTCHA handling, external AI provider or invented vacancy details were added.
- Manual campaigns and publication history are stored locally in the existing SQLite database; posters are copied under `CampaignAssets\manual_campaigns`.

## 2026-11-27 — High-traction recruitment content engine

### Added
- `content_engine.py` with ten distinct verified-only content strategies.
- Group suitability assessment using name, notes and recorded permissions; prohibited groups are skipped.
- Explainable ten-factor content quality scoring with improvement suggestions.
- Content version history with approval, publication outcome, reminder, enquiries, applications and qualified applications.
- Evidence-based recommendations that require sufficient real results before naming a best approach.
- SVG/HTML recruitment posters with Bold, Clean and Compact layouts and clear WhatsApp contact.
- Sixth UI tab: `Content engine`, with editable preview, approval, history and metrics capture.
- Seven new unit tests for generation, distinctness, verification, group rules, scoring, posters and outcomes.

### Data safety
- Source files and database backed up to `backups\content_20261127_084056` before changes.
- No invented vacancies, employers, salaries, benefits, deadlines, guarantees or activity statistics.

## 2026-11-27 — Campaign media and publishing setup

### Added
- Campaign poster/video attachment with local copying, validation and open/clear actions.
- Campaign configuration fields: country, category, vacancy reference, dates, approval and status.
- `publishing.py` module with additive schema, asset validation, group config storage and readiness calculation.
- `group_config` table for per-group enabled state, permission, approval flag, category, country, expected media and notes.
- "All-group publishing setup" table with per-group and bulk configuration dialogs.
- Assisted preparation that opens the group, copies the advert and opens attached media for manual upload.
- Four new unit tests for publishing configuration and assets.

### Changed
- Save/load/delete campaign now includes the new configuration fields.
- Readiness is computed from group setup plus campaign approval and attached media.

### Data safety
- Source files and database backed up to `backups\publishing_20261127_063237` before changes.
- No Facebook credentials, cookies, CAPTCHA handling or automated Publish clicks were added.

## 2026-11-27 — ZIP quality ranking

### Added
- `Add data as ZIP • ranked quality` section in the Facebook import tab.
- Transparent completeness score with High/Usable/Review/Low bands and explicit reasons.
- Quality-based sorting in the ranked section and preview dialog.
- `Minimum score` and `Only usable` controls.
- `Import high-quality only` action that records low-scoring valid rows as `skip`.
- `skipped_count` on import batches and `quality_score` / `quality_band` on import rows.
- Three new unit tests covering ranking, duplicate/invalid ordering and skipped-row history.

### Changed
- URL-derived numeric IDs are now labelled as derived from URL rather than present in the export.
- Import history CSV includes quality score and band.

### Data safety
- Source files and database backed up to `backups\quality_20261127_052142` before changes.
- Migration remains additive; no existing row was deleted or rewritten.

## 2026-11-27 — Phase 1 and Phase 2

### Added
- `facebook_import.py`: safe, offline Facebook export import engine.
- Direct ZIP upload with in-memory inspection, nested ZIP support and path/ZIP-bomb protections.
- CSV, JSON, HTML, HTM and TXT parsers.
- Facebook group URL validation, canonical URLs and numeric group ID extraction.
- Duplicate detection against existing groups and within the current batch.
- Preview dialog with candidate counts, warnings, unsupported files and SHA-256.
- Explicit confirmation before import.
- `import_batches` and `import_rows` tables with row-level dispositions and reasons.
- `Facebook import` UI tab and import history CSV export.
- Additive schema migration for `groups` metadata fields.
- `tests/test_facebook_import.py` with 16 automated tests.
- `run_tests.bat`.
- Required project documentation files.

### Changed
- `ruffy_campaign_manager.py` now imports and uses the new import engine.
- Groups tab shows `source` column.
- CSV import uses the same preview/confirm workflow as other supported files.
- Group add/edit and manual URL validation now use canonical Facebook group URL rules.
- Group export includes `source` and `facebook_group_id`.
- `group_tracker_template.csv` extended with backward-compatible columns.
- `README.txt` updated with import instructions and safety notes.

### Fixed
- Default advert and ready-to-review dialog displayed literal `\n` instead of line breaks.
- Publication outcome could record stale group/campaign IDs after changing selections.
- URL validation rejected valid `facebook.com/groups/...` and query-string URLs.
- Unused `webbrowser` import removed.

### Data safety
- Source files and database backed up to `backups\baseline_20261127_043734`.
- Migration is additive and idempotent; no existing row was deleted or rewritten.
