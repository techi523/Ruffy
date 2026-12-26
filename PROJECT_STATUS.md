# Project Status

Last updated: 2026-11-27

## Baseline Assessment

The existing application was a single-file Python 3 desktop app using only the standard library:

- `ruffy_campaign_manager.py`: Tkinter UI, SQLite access, group/campaign/activity logic, Brave-assisted publishing.
- `README.txt`, `run_campaign.bat`, `group_tracker_template.csv`.
- Database: `%USERPROFILE%\RuffyAgencyCampaignManager\ruffy_campaigns.sqlite3`.
- Tables before upgrade: `groups`, `campaigns`, `activity`. All were empty.
- No tests, no dependency manifests, no project documentation, no AI/import/applicant modules.
- Working: manual groups, basic CSV import/export, campaign save/load/delete, assisted publishing, activity log, dedicated Brave profile.
- Partially working: URL validation accepted only three URL prefixes; duplicate/invalid CSV rows were silently skipped; permission gate was advisory only.
- Broken: literal `\n` text in the default advert and ready-to-review dialog; stale group/campaign IDs when saving an outcome.
- Missing: Facebook ZIP import, preview/confirmation, import history, group intelligence, applicants, WhatsApp integration, analytics, AI, automation, RBAC.

The existing architecture was preserved. No framework, paid service or cloud dependency was introduced.

## Completed This Milestone

### Phase 1 — Inspection and preservation
- Inspected every source file, the runtime database and launcher.
- Backed up source files and database to `backups\baseline_20261127_043734`.
- Confirmed no secrets in source or database; one hardcoded WhatsApp contact URL is documented in README.
- Produced this baseline.

### Phase 2 — Facebook import engine
- Added `facebook_import.py` with safe, offline parsing for ZIP, CSV, JSON, HTML, HTM and TXT.
- Added a fifth UI tab: `Facebook import`.
- Direct ZIP upload works, including nested ZIPs to depth 2.
- Parses common field names and arbitrary Facebook group URLs found in structured data or text.
- Validates group URLs and extracts IDs where present.
- Deduplicates against existing groups and within a batch.
- Preview dialog shows import/duplicate/invalid counts, unsupported files, warnings and SHA-256.
- Import requires explicit confirmation.
- Import batches and per-row outcomes are stored in `import_batches` and `import_rows`.
- Added CSV export of full import history.
- Migrated `groups` with additive columns: `facebook_group_id`, `source`, `source_key`, `imported_at`, `last_checked`.
- Existing records are preserved; migration is idempotent.

### Phase 2 quality-ranking addition
- Added an `Add data as ZIP • ranked quality` section to the Facebook import tab.
- Added transparent completeness scoring: valid URL, name, ID source, permission clarity, notes and source structure.
- Records are sorted highest-quality-first in both the ZIP section and the preview dialog.
- Added `Minimum score` and `Only usable` controls.
- Added `Import high-quality only`, which records lower-scoring valid records as `skip` in history.
- Added additive history fields: `import_batches.skipped_count`, `import_rows.quality_score`, `import_rows.quality_band`.
- Score is explicitly data completeness only; no engagement or recruitment-suitability figures are invented.

### Campaign media and publishing setup
- Added `publishing.py` for additive schema, asset validation/copying, group config storage and readiness calculation.
- Campaigns now store target country, category, vacancy reference, dates, approval, status, poster path and video path.
- Posters/videos are copied into `%USERPROFILE%\RuffyAgencyCampaignManager\CampaignAssets`; originals are untouched.
- Added `group_config` table with enabled, permission, approval, category, country, expected media and notes per group.
- Added an all-group readiness table, per-group setup dialog and bulk setup dialog.
- Added assisted preparation that opens the group, copies the advert and opens attached media for manual upload.
- Automatic posting is intentionally not implemented; no credentials, cookies, CAPTCHA handling or Publish clicks are used.

### High-traction recruitment content engine
- Added `content_engine.py` with ten distinct strategies: direct, opportunity, eligibility, FAQ, trust/process, authorised success-story guidance, education, short post, poster caption and follow-up.
- Vacancy data is only presented as verified when the user explicitly verifies it; otherwise the output is labelled general recruitment information and not a job offer.
- Group suitability uses recorded name, notes and permissions; prohibited groups are skipped and no activity statistics are invented.
- Explainable ten-factor quality scoring covers headline, relevance, clarity, accuracy, trust, readability, WhatsApp CTA, conversion instruction, group suitability and compliance.
- Content history stores version, campaign, group, strategy, approval, reminder, publication outcome and real enquiry/application/qualified counts.
- Recommendations require at least three published records with qualified applications before naming a best approach.
- Generated posters use SVG/HTML with Bold, Clean and Compact layouts, Ruffy branding and the fixed WhatsApp contact.

### Manual Campaign Publisher
- Added `manual_publisher.py` with additive `manual_campaigns`, `manual_campaign_groups` and `manual_publish_history` tables.
- Added a seventh UI tab: `Manual publisher`, for user-supplied text and posters rather than generated vacancy content.
- Original pasted content is stored separately from edited/enhanced content and can be restored.
- Local drafts auto-save to `manual_publisher_draft.json`; saved campaigns and selected groups persist in SQLite.
- Posters are extension/size validated, copied under `CampaignAssets\manual_campaigns`, previewed where supported and reusable across campaigns.
- Group filtering shows permissions, hides prohibited groups by default and labels unknown permissions for manual admin verification.
- Six deterministic local enhancements improve advertisement structure, headline, readability, community adaptation, brevity and alternatives without inventing facts.
- Preview shows exact text and poster; preparation copies text/media, opens selected groups in the dedicated Brave profile and still requires human posting.
- Publication outcomes and real enquiry/application/qualified metrics are recorded only after explicit user confirmation.

### Fixes
- Corrected literal newline bugs in the starter advert and publishing confirmation.
- Fixed stale publication outcome IDs.
- Replaced narrow URL prefix checks with canonical Facebook group URL validation.
- Removed unused `webbrowser` import.

## Feature Status

| Feature | Status | Notes |
|---|---|---|
| Manual group tracking | Working | Extended with source and Facebook ID columns. |
| CSV import/export | Working | CSV import now uses the new preview/confirm flow. |
| Facebook ZIP import | Working | Tested with nested ZIP, invalid archive, traversal and oversize members. |
| Import history and audit | Working | Batch and row-level history exportable as CSV. |
| Campaign drafts | Working | Extended with configuration fields and media attachment. |
| Campaign media | Working | Poster/video copied locally and prepared for manual upload. |
| Per-group publishing setup | Working | Readiness table with per-group and bulk configuration. |
| Assisted publishing | Working | Opens group, copies advert and opens media; no automated posting. |
| Recruitment content generation | Working | Ten verified-only strategies with group targeting and editable preview. |
| Content quality scoring | Working | Explainable ten-factor score; not an engagement prediction. |
| Poster generation | Working | SVG/HTML layouts with branding, verified facts and WhatsApp CTA. |
| Content outcomes learning | Working | Evidence threshold prevents naming a winner without sufficient data. |
| Manual Campaign Publisher | Working | User-supplied text/posters, local draft recovery, group selection, exact preview and human-confirmed outcomes. |
| Local manual-publish enhancements | Working | Deterministic local formatting/clarity actions; original text is preserved and no facts are invented. |
| One-click campaign creation and execution | Working | Instruction-to-post generation, approval, queues, assisted Brave execution, explicit outcomes, pause/resume/stop/skip/retry, restart recovery and reports; no automatic Publish click. |
| Autonomous campaign engine | Working locally | One instruction generates variations, validates and approves eligible content, selects destinations, builds the queue, runs authorized API operations, retries temporary failures, audits decisions and reports results; assisted destinations remain human-published. |
| Group intelligence scoring | Partial | Relevance and allowed checks implemented; deeper activity/reputation scoring later. |
| AI assistant | Not implemented | External/provider-backed assistant remains Phase 6; manual publisher uses deterministic local enhancement only. |
| WhatsApp integration | Not implemented | Phase 5. |
| Applicant management | Not implemented | Phase 5. |
| Analytics dashboard | Not implemented | Phase 6. |
| Automation workflows | Working locally | Autonomous campaign pipeline is implemented; official Meta publishing activates only with real credentials and explicit destination authorization. |
| Audit trail for autonomous decisions | Working | Settings, runs, validation checks, destination reasons, publishing decisions and reports persist in additive SQLite tables. RBAC remains not implemented. |

## Verification

- `python -m unittest discover -s tests -v`: 74 tests, all passed (baseline was 38).
- Real database migration smoke test: tables present, quality/skipped, campaign media and `content_history` present; original row counts preserved at 0.
- GUI startup smoke test: nine tabs present, ranked ZIP, all-group setup, Content engine, Manual publisher, Create & execute and Autonomous sections present, no startup errors (`UI_SMOKE_OK`).
- End-to-end ZIP ranking smoke test: complete record scored 100/High and sparse record scored 59/Review; complete record ranked first.
- High-quality-only smoke test: one imported, one skipped, batch counts `(1 imported, 1 skipped)`, skip retained in history.
- Publishing setup smoke test: configured group with poster showed readiness `Ready` in the all-group table.
- Campaign media smoke test: copied poster path reappeared after loading the saved campaign.
- Content engine smoke test: ten variants generated, preview contained WhatsApp, quality showed `93/100 (High)`, one history row saved, SVG/HTML posters created.
- Manual publisher smoke test: user text saved/reopened, original preserved after enhancement, uploaded poster persisted, selected group linked, publication outcome recorded and metrics `(4, 2, 1)` read back (`MANUAL_FULL_OK`).
- One-click workflow smoke test: instruction generated an approved post, queue excluded ineligible groups, Brave URL opened, explicit outcomes/retry recorded, pause/resume/stop worked, report/history generated, and restart recovery paused the campaign (`ONE_CLICK_UI_OK`).
- Autonomous workflow smoke test: one instruction generated variations, passed validation, was auto-approved, classified allowed and prohibited destinations, built the queue, reported zero publications, supported pause/resume/stop and restored run history after restart (`AUTONOMOUS_UI_OK`).
- Final live DB check after autonomous migration and restart: `INTEGRITY ok`, `FOREIGN_KEY_CHECK []`, 78 groups, 78 group config rows, one saved campaign, 78 one-click queue rows, 21 autonomous settings, 0 autonomous runs, 0 confirmed publications, app PID `27808`.

## Next Milestone

Phase 3: group categorisation, search/filter/sort, import history UI improvements, relevance scoring and group status tracking.
