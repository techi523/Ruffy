# Architecture

## Technology

- Python 3.10+ standard library only.
- Tkinter / ttk desktop UI.
- SQLite local database.
- Brave browser launched with a dedicated `--user-data-dir` profile for manual Facebook login.
- No web server, network calls, paid services, third-party runtime dependencies or cloud storage.

## Modules

| Path | Responsibility |
|---|---|
| `ruffy_campaign_manager.py` | Application entry point, Tkinter UI, database connection, group/campaign/activity workflows, Brave-assisted publishing. |
| `facebook_import.py` | Pure import engine: safe archive reader, format parsers, URL validation, dedupe preparation, quality scoring/ranking, schema migration and atomic import commit. |
| `publishing.py` | Additive campaign/group publishing schema, media validation/copying, group config storage and readiness calculation. |
| `content_engine.py` | Verified-only recruitment content strategies, group assessment, explainable quality scoring, SVG/HTML posters and outcomes history. |
| `manual_publisher.py` | User-supplied campaign text/posters, additive manual tables, local drafts, deterministic local enhancements and human-confirmed publication history. |
| `one_click_campaign.py` | Instruction parsing, verified-only generation, approval gates, additive campaign/queue/activity tables, eligibility evaluation, assisted execution state, restart recovery and reports. |
| `autonomous_campaign.py` | Autonomous settings/runs/decisions/results tables, content validation and approval engine, variation generation, destination classification, queue creation, official Meta adapter, retry handling, restart recovery and reports. |
| `tests/test_facebook_import.py` | Automated unit tests for parsing, validation, security, deduplication, migration and history. |
| `tests/test_publishing.py` | Automated unit tests for publishing schema, media assets, group config and readiness. |
| `tests/test_content_engine.py` | Automated unit tests for content strategies, verification rules, group assessment, scoring, posters and outcomes. |
| `tests/test_manual_publisher.py` | Automated unit tests for pasted text, drafts, original preservation, selected groups, posters and explicit outcomes. |
| `tests/test_one_click_campaign.py` | Automated unit tests for verified-only generation, approval, queue rules, explicit outcomes, retry, reporting, restart recovery and data preservation. |
| `tests/test_autonomous_campaign.py` | Automated unit tests for settings, approval/rejection, duplicate prevention, destination classification, explicit Meta authorization, mocked publication, retry, restart recovery and report integrity. |
| `run_campaign.bat` | Windows launcher. |
| `run_tests.bat` | Windows test runner. |

The UI layer calls the import engine through a small API:

- `scan_file(path)` / `scan_bytes(data, filename)` return a `ScanResult`.
- `prepare_import(records, connection)` returns `PreparedRecord` rows with status `import`, `duplicate` or `invalid`.
- `commit_import(connection, prepared, batch_info)` writes the batch and rows atomically.
- `score_quality`, `sort_by_quality` and `mark_low_quality_skipped` rank candidates by data completeness and support high-quality-only imports.
- `migrate_schema(connection)` adds import tables and additive group columns idempotently.
- `publishing.py` adds `migrate_publishing_schema`, `copy_campaign_asset`, `save_group_config`, `bulk_apply_group_config` and `calculate_readiness` for the assisted publishing workflow.
- `content_engine.py` exposes `Vacancy`, `generate_content`, `generate_all`, `assess_group`, `score_content`, `generate_poster_svg`, `save_content_history`, `record_publication`, `update_metrics` and `recommendations`.
- `manual_publisher.py` exposes `migrate_schema`, `create_manual_campaign`, `save_manual_campaign`, `get_manual_campaign`, `set_campaign_groups`, `copy_poster`, `reuse_poster`, `save_draft`, `load_draft`, `enhance`, `record_manual_publication`, `update_manual_metrics` and `list_publication_history`.
- `one_click_campaign.py` exposes `migrate_schema`, `parse_instruction`, `generate_from_instruction`, `create_campaign`, `save_campaign`, `evaluate_groups`, `build_queue`, `next_queue_item`, `mark_opened`, `record_result`, `retry_failed`, `set_status`, `activity_rows` and `build_report`. The UI layer only opens canonical group URLs, copies approved text and opens posters; every publication result is entered explicitly.
- `autonomous_campaign.py` exposes `migrate_schema`, `get_settings`, `save_settings`, `validate_content`, `generate_variations`, `select_destinations`, `MetaGraphPublisher`, `execute_authorized`, `start_run`, `resume_run`, `set_run_status`, `run_summary` and `build_report`. Credentials come from environment variables; only explicitly authorized destinations may be published through the official adapter. All other destinations remain pending assisted publication.

## Database

Runtime path: `%USERPROFILE%\RuffyAgencyCampaignManager\ruffy_campaigns.sqlite3`

### Existing tables, preserved

- `groups`: `id`, `name`, `url` (unique), `permission`, `notes`, `active`.
- `campaigns`: `id`, `title`, `message`, `created_at`.
- `activity`: `id`, `group_id`, `campaign_id`, `status`, `updated_at`, `notes`.
- `campaigns` is extended in place with `target_country`, `target_category`, `vacancy_reference`, `start_date`, `end_date`, `approved`, `status`, `poster_path` and `video_path`.

### Additive migration

`groups` gains:

- `facebook_group_id TEXT`
- `source TEXT NOT NULL DEFAULT 'manual'`
- `source_key TEXT`
- `imported_at TEXT`
- `last_checked TEXT`

Partial indexes are created on `source_key` and `facebook_group_id`.

### New tables

- `import_batches`: one row per scan/confirmed import, with filename, type, SHA-256, timestamps and counts including `skipped_count`.
- `import_rows`: one row per candidate record with disposition, reason, matched group ID, `quality_score` and `quality_band`.
- `group_config`: one row per configured group with `enabled`, `permission`, `approval_required`, `category`, `country`, `asset_policy`, `notes` and `updated_at`.
- `content_history`: one row per generated content version with campaign/group, strategy, fingerprint, quality score, approval, reminder, publication outcome and real enquiry/application counts.
- `manual_campaigns`: one row per user-supplied campaign with original text, edited text, approved text, poster path and status.
- `manual_campaign_groups`: selected group links for each manual campaign.
- `manual_publish_history`: explicit human-confirmed publication outcomes with real enquiry/application/qualified counts.
- `one_click_campaigns`: original instruction, generated/approved copy, selection mode, limits, status, poster path and links to the parent campaign.
- `one_click_queue`: one eligibility-checked row per target group with status, reason, opened/confirmed timestamps and explicit outcome.
- `one_click_activity`: campaign/queue/admin actions with timestamps and details, used by the history view and restart recovery.
- `autonomous_settings`: persistent AUTONOMOUS CAMPAIGN SETTINGS with descriptions and update timestamps.
- `autonomous_runs`: one run per autonomous instruction with validation status/details, approved content, poster path, variations, fingerprint, summary and report path.
- `autonomous_decisions`: audit records for generation, validation, approval, selection, queueing, publishing, recovery and control actions.
- `autonomous_results`: one destination result per run with status, method, reason, attempts and confirmation time.

Foreign keys are enabled on every connection. Deleting a group nulls its `import_rows.group_id` reference so history is retained.

## Import Data Flow

1. User selects a file in the `Facebook import` tab.
2. `scan_file` reads bytes with a hard size limit and computes SHA-256.
3. ZIP entries are inspected in memory. Unsafe names, encrypted entries, symlinks and oversized members are skipped with warnings. Nested ZIPs are recursed with a depth limit.
4. Supported files are decoded and parsed into `ImportRecord` objects.
5. `prepare_import` validates URLs, reconstructs URLs from numeric IDs where available, marks missing names explicitly, checks duplicates and assigns a transparent quality score.
6. `sort_by_quality` places usable records first, then duplicates, skipped rows and invalid rows.
7. `ImportPreviewDialog` presents the ranked outcome. Nothing is written until the user confirms.
8. `commit_import` inserts accepted groups, records every row disposition with quality metadata and updates batch counts in one transaction.
9. Campaign media is selected in the UI, validated by `copy_campaign_asset` and copied under `%USERPROFILE%\RuffyAgencyCampaignManager\CampaignAssets`.
10. Group publishing setup is stored in `group_config` through per-group or bulk dialogs.
11. `calculate_readiness` combines campaign approval/media with group setup, and assisted preparation opens the group, copies the advert and opens media for manual upload.
12. The `Content engine` tab builds a `Vacancy` from user-entered fields and skips prohibited groups using `assess_group`.
13. `generate_content` / `generate_all` produce editable variants; `score_content` returns an explainable score and suggestions.
14. `save_content_history` stores approved variants, then real publication status and enquiry/application metrics are recorded for evidence-based `recommendations`.
15. The `Manual publisher` tab stores user-supplied original/edited text, a local JSON draft, selected groups and a validated poster copy under `%USERPROFILE%\RuffyAgencyCampaignManager\CampaignAssets\manual_campaigns`.
16. Deterministic local `enhance` actions modify only edited text; the exact-text preview is copied to the clipboard for manual paste.
17. `prepare_manual_publishing` opens selected group URLs in the dedicated Brave profile for human review and does not click Publish.
18. `record_manual_publication` and `update_manual_metrics` persist only outcomes entered by the user.

## Security Boundaries

- No archive extraction to disk.
- No Facebook password, OTP or cookie handling.
- No automated browser clicks, form submissions, media uploads or background posting.
- No outbound network requests from the import engine.
- Input sizes, entry counts and expansion limits are enforced.
- SQLite parameters are used for all writes.
- Content generation never invents vacancies, employers, salaries, benefits, deadlines or engagement predictions.
- Recommendations require recorded real results before naming a best-performing approach.
- Manual publisher originals are preserved separately from edited/enhanced copy.
- Manual publisher posters are validated by extension and size and addressed only by safe relative paths.
- Manual publisher group selection excludes prohibited groups by default and labels unknown permissions.
- Manual publisher preparation uses human review; no automatic posting, uploads, CAPTCHA handling or credential capture is used.

## Extension Points

- New export formats can be added in `parse_file_bytes`.
- New group metadata fields can be added through additive migrations.
- Future modules can reuse `ImportRecord`, `PreparedRecord`, `build_existing_index` and `commit_import`.
- Analytics/AI/applicant modules should consume SQLite tables directly and remain local-first.
