# Security Audit

Date: 2026-11-28
Scope: static source review of the Python/Tkinter application, SQLite schema, import parser, publishing helpers, manual publisher, one-click campaign workflow, autonomous campaign engine, content engine and automated tests. This was not a penetration test and no live Facebook session was used.

## Result

Static pre-repair review found 0 Critical, 2 High, 5 Medium, 5 Low and 8 Informational issues. The two High findings and all Medium findings were repaired and covered by regression tests where practical. No credentials, cookies, tokens, OTPs or API secrets are stored by the application, tests or documentation.

## Repaired findings

| Severity | Finding | Repair | Verification |
|---|---|---|---|
| High | Group/campaign deletion could remove parent rows after partial child changes and leave a transaction open, causing partial data loss. | Delete is blocked when dependent content/history/manual rows exist; remaining cleanup runs inside one transaction with rollback. | Static review; dependency paths require interactive confirmation and are recorded as not dynamically tested. |
| High | CSV exports wrote raw cell values, allowing spreadsheet formula execution from imported group names or notes. | `safe_csv_cell()` prefixes values beginning with `=`, `+`, `-`, `@`, tab or carriage return with a single quote. All group, activity and import-history exports use `safe_csv_rows()`. | `UI_SMOKE_OK` checked helper output; code path reviewed. |
| Medium | Facebook export records from notifications/feed/activity files were treated as groups, producing false positives in the live database. | Non-group source filenames are skipped with a warning; JSON objects require group evidence; URL-only strings on activity files are ignored. | `test_activity_export_files_are_skipped`; other import tests still pass. |
| Medium | Permission text such as "not allowed" or "not approved" was classified as allowed/present. | Explicit negatives map to `No recruitment posts`; ambiguous negatives map to `Unverified`. | `test_permission_negatives_are_not_treated_as_allowed`. |
| Medium | JSON walking had no node cap and ZIP budgets were per member, allowing resource exhaustion. | Added `MAX_JSON_DEPTH = 60`, `MAX_JSON_NODES = 100000`, shared ZIP entry/byte budgets and declared-size enforcement. | `test_json_node_limit_bounds_work`; existing ZIP tests pass. |
| Medium | `commit_import()` committed per operation without a full rollback path. | Batch, group and row inserts now commit once or roll back on any exception. | `test_commit_import_rolls_back_on_failure` using a database trigger. |
| Medium | Campaign save inserted a duplicate row instead of updating the selected campaign. | Existing selected campaign is updated in place; new campaigns only insert when no valid selection exists. | Static review and full regression suite; interactive dialog remains a manual verification item. |
| Medium | Comboboxes retained stale group/campaign values after add/delete/import. | Refresh methods reset stale values to the first current item or blank. | `UI_SMOKE_OK` with a deliberately stale group selection. |
| Medium | Media paths relied on relative strings and suffix checks only. | Paths are resolved and contained within the configured asset root; suffixes are rechecked; magic-byte headers are validated; same-second filenames no longer collide. | `test_mislabelled_media_and_traversal_are_rejected`; `test_asset_copy_does_not_overwrite_same_second_file`; `test_invalid_poster_content_and_paths_are_rejected`. |
| Low | Manual publication records could default to Published without an explicit outcome. | The backend whitelist requires an explicit allowed outcome. | `test_publication_outcome_must_be_explicit`. |
| Low | Content-engine notes were wiped when a blank note was passed; metrics accepted negative and impossible qualified counts. | Blank notes preserve the existing note; metrics are clamped to non-negative values and qualified applications cannot exceed applications. | `test_blank_publication_note_preserves_existing_note`; `test_metrics_are_clamped_to_valid_values`. |
| Low | Manual draft JSON could assume integer IDs or list types. | Draft loading type-guards titles, text, poster path, status, campaign ID and selected group IDs. | Static review and headless UI smoke. |
| Low | Duplicate group URL edits could fail with an unhandled integrity error. | Edit now catches `sqlite3.IntegrityError`, rolls back and reports a duplicate URL. | Static review; dialog requires manual verification. |
| Low | Prepared publishing URLs were passed from storage without revalidation. | Both prepared publishing paths call `normalise_group_url()` again before launching Brave. | Static review. |

## One-click workflow controls

| Control | Implementation | Verification |
|---|---|---|
| No invented vacancy facts | The instruction parser only marks `Verified ...` labels as verified; unlabelled details stay unverified and no employer, salary, benefit, licence or deadline is fabricated. | `test_generation_uses_verified_facts_without_invention`; `test_unlabelled_details_are_not_presented_as_verified`. |
| Human approval gate | Generated text must be reviewed and explicitly approved before queueing; changing previously approved copy requires confirmation and the original instruction is preserved. | `ONE_CLICK_UI_OK`; `test_save_refuses_to_overwrite_approved_content_without_confirmation`. |
| Eligibility and review gates | Prohibited and unknown-permission groups are excluded by default; manual approval is explicit and marked for review; previously attempted groups can be excluded across campaigns. | `test_queue_excludes_prohibited_and_unknown_groups`; `test_manual_approval_allows_unknown_group_with_review`; `test_exclude_attempted_groups_across_campaigns`. |
| Assisted-only execution | Canonical group URLs are revalidated; the app opens the dedicated Brave profile, copies text and opens the poster only. It does not click Publish, enter credentials, read cookies, scrape private data, solve CAPTCHAs or handle OTPs. | `ONE_CLICK_UI_OK`; static review. |
| Explicit outcomes and safe recovery | A queue row cannot be marked published without an explicit outcome; interrupted runs are paused and opened-but-unconfirmed rows require review, so restart never assumes publication. | `test_results_require_explicit_outcome_and_retry_resets_failed_group`; `test_recovery_pauses_running_campaign_without_assuming_publication`. |
| Data preservation | New one-click tables are additive and idempotent; campaign deletion is blocked while linked one-click records exist. | `test_existing_campaigns_and_groups_remain_intact`; live DB integrity check after restart. |

## Autonomous workflow controls

| Control | Implementation | Verification |
|---|---|---|
| No fabricated evidence | Only facts explicitly labelled as verified in the administrator instruction are eligible for automatic approval. Guarantees, invented licences, success stories and sensitive-data requests are rejected. | `test_content_is_automatically_approved_when_mandatory_checks_pass`; `test_unsupported_claims_are_rejected`; `test_unlabelled_specific_claims_need_information`. |
| Automatic approval boundary | `APPROVED` requires every mandatory check to pass; `REJECTED`, `NEEDS INFORMATION` and `NEEDS HUMAN REVIEW` stop the run without publication. | `test_default_settings_keep_autonomous_and_publishing_off`; `AUTONOMOUS_UI_OK`. |
| Destination authorization | Unknown permissions are never treated as permission. Prohibited, invalid, previously attempted and approval-required groups are rejected with reasons. | `test_group_selection_classifies_allowed_assisted_and_rejected_destinations`. |
| Official integration boundary | The Meta adapter activates only with an access token, app id, granted permissions and explicit destination IDs from environment variables. No deprecated permission or group-membership right is assumed. Tokens are not written to SQLite or reports. | `test_no_api_credentials_means_no_authorized_publication`; `test_publisher_requires_explicit_group_authorization`; `test_mocked_official_publication_records_confirmed_result`. |
| No fake publication | Published status requires a Meta publication id from the official adapter or an explicit human outcome. Assisted destinations remain pending and are never submitted by the app. | `test_report_records_audit_without_fake_publication`; `AUTONOMOUS_UI_OK`. |
| Error recovery | Only retriable technical failures are retried within configured limits; every retry and failure is logged and other destinations continue. | `test_temporary_failure_is_retried_and_recorded`. |
| Restart safety | Interrupted autonomous runs are paused; no publication is assumed. | `test_restart_recovery_pauses_interrupted_runs`. |

## Remaining risks

- The live database contains 78 imported group rows from earlier exports that may include false positives. They were preserved deliberately. Cleanup requires user approval and a separate backup.
- The posting workflow is human-controlled. The app cannot guarantee that a user will obey group rules or publish only permitted content.
- The dedicated Brave profile contains any manual Facebook login session. It must be protected and never shared.
- Header/signature validation is a safety check, not antivirus scanning. Only use media from trusted sources.
- Real Facebook, WhatsApp and external AI integrations were not exercised because no authorised test accounts or credentials were available. The official Meta adapter is mocked in tests and remains inactive until real credentials and destination authorization are provided.
- Autonomous settings and environment variables can enable official API publishing. They must be controlled by an administrator; no credential values are shown in the UI or reports.

## Data handling

- All automated tests use temporary SQLite databases and synthetic records.
- No real applicant details, passwords, cookies, tokens or Facebook sessions are written to tests or documentation.
- Pre-change source, docs, tests, database, draft and assets were backed up to `backups\audit_20261127_121616`; the pre-one-click copy is `backups\oneclick_20261128_022721`; the pre-autonomous copy is `backups\autonomous_20261128_033717`.
