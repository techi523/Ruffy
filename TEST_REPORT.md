# Test Report

Date: 2026-11-28
Scope: full audit regression after repairs, one-click campaign creation and assisted execution, plus autonomous campaign engine upgrade.

## Commands and result

```text
python -m py_compile ruffy_campaign_manager.py one_click_campaign.py autonomous_campaign.py manual_publisher.py content_engine.py publishing.py facebook_import.py tests\test_facebook_import.py tests\test_publishing.py tests\test_content_engine.py tests\test_manual_publisher.py tests\test_one_click_campaign.py tests\test_autonomous_campaign.py
python -m unittest discover -s tests -v
python "C:\Users\Admin\AppData\Local\Temp\opencode\ui_smoke_audit.py"
python "C:\Users\Admin\AppData\Local\Temp\opencode\manual_full_check.py"
python "C:\Users\Admin\AppData\Local\Temp\opencode\one_click_ui_check.py"
python "C:\Users\Admin\AppData\Local\Temp\opencode\autonomous_ui_check.py"
```

Compile check: passed.
Automated result: `Ran 74 tests in 21.205s ... OK`.
Failed: 0. Skipped: 0. Unexpected errors: 0.
Smoke results: `UI_SMOKE_OK`, `MANUAL_FULL_OK`, `ONE_CLICK_UI_OK`, `AUTONOMOUS_UI_OK`.

Baseline before repairs: 38 tests passed. The 36 added regression tests cover false-positive imports, permission negation, JSON node limits, atomic import rollback, media signature/path containment, filename collision, publication outcome validation, note preservation, metric clamping, invalid poster paths, the safe example post, mislabelled desktop images, GIF/BMP poster support, verified-only one-click generation, unlabelled fact handling, overwrite confirmation, queue exclusion rules, explicit outcomes, retry, reporting, restart recovery, existing-data preservation, autonomous settings, automatic approval, rejection, needs-information handling, duplicate prevention, destination classification, explicit API authorization, mocked official publication, retry logging, restart recovery and report integrity.

## Automated tests

| Test | Expected | Actual | Result |
|---|---|---|---|
| `test_url_validation` | Accept valid Facebook group URLs; reject profile/foreign/malformed URLs | Expected values returned | Pass |
| `test_csv_scan_extracts_records` | Extract two valid CSV rows and skip malformed row | Two correct records | Pass |
| `test_json_scan_recursive` | Extract nested JSON group objects | Two unique records | Pass |
| `test_html_anchor_scan` | Extract group names from anchors | Two correct records | Pass |
| `test_txt_line_scan` | Extract labelled and bare URL records | Two correct records | Pass |
| `test_zip_scan_with_nested_archive` | Parse outer HTML and inner ZIP JSON | Both records found | Pass |
| `test_zip_path_traversal_skipped` | Skip unsafe path, keep safe CSV | Warning and one safe record | Pass |
| `test_oversized_zip_member_skipped` | Skip member above patched limit | Warning and no records | Pass |
| `test_invalid_archive_raises` | Invalid ZIP raises | Exception raised | Pass |
| `test_unsupported_file_reported` | Unsupported extension reported | `photo.png` reported | Pass |
| `test_no_group_data_reported` | Plain text produces no records | Empty result | Pass |
| `test_large_file_rejected` | File above patched limit raises `ValueError` | `ValueError` raised | Pass |
| `test_migration_preserves_existing_rows` | Additive migration preserves rows/columns/tables | Original row intact | Pass |
| `test_prepare_dedupe_existing_and_batch` | Existing/new/duplicate/invalid statuses correct | Correct status order | Pass |
| `test_commit_import_records_history` | Batch, rows and group metadata written | Counts and metadata correct | Pass |
| `test_missing_name_is_reported_not_invented` | Missing name explicitly labelled | Unknown label and note recorded | Pass |
| `test_quality_scoring_ranks_complete_records_first` | Complete record ranks above sparse record | High band first | Pass |
| `test_duplicate_and_invalid_rank_after_imports` | Valid ranks before duplicate/invalid | Correct order and bands | Pass |
| `test_low_quality_rows_are_skipped_and_recorded` | Low-quality valid row becomes `skip` | One imported, one skipped | Pass |
| `test_activity_export_files_are_skipped` | Notification JSON skipped with warning | No records; warning present | Pass |
| `test_permission_negatives_are_not_treated_as_allowed` | Negatives mapped to restricted/unverified | `No recruitment posts` and `Unverified` | Pass |
| `test_json_node_limit_bounds_work` | JSON node cap limits extracted records | Records <= patched cap | Pass |
| `test_commit_import_rolls_back_on_failure` | Import failure rolls back group and batch inserts | Trigger failure left 0 groups and 0 batches | Pass |
| `test_migration_adds_asset_and_config_columns` | Publishing columns/config table added | All required columns present | Pass |
| `test_copy_campaign_asset_validates_and_stores` | Valid PNG copied; `.txt` rejected | Copy succeeded; `ValueError` raised | Pass |
| `test_mislabelled_media_and_traversal_are_rejected` | Bad signature and traversal paths rejected | All returned `None` or raised | Pass |
| `test_asset_copy_does_not_overwrite_same_second_file` | Two same-second copies produce different names | Different relative paths | Pass |
| `test_save_and_bulk_apply_group_config` | Single and bulk config persist | Values read back correctly | Pass |
| `test_readiness_progression_from_setup_to_ready` | Readiness advances through permission/approval/asset states | Expected sequence returned | Pass |
| `test_generate_all_strategies_include_required_sections` | Ten strategies include required sections and no unverified offer | All checks passed | Pass |
| `test_strategies_are_distinct` | Ten unique fingerprints | Ten unique values | Pass |
| `test_verified_fields_are_included` | Verified salary/employer/deadline included | All present | Pass |
| `test_group_assessment_detects_rules_and_relevance` | Relevant group allowed; no-recruitment blocked | Correct classification | Pass |
| `test_scoring_flags_false_claims` | Guarantees reduce score and appear in suggestions | Score dropped; suggestion present | Pass |
| `test_poster_uses_verified_information_only` | Unverified salary excluded; verified included | SVG checks passed | Pass |
| `test_history_outcomes_metrics_and_recommendations` | Recommendations require sufficient real results | Threshold behaviour correct | Pass |
| `test_blank_publication_note_preserves_existing_note` | Blank note does not wipe prior note | Original note retained | Pass |
| `test_metrics_are_clamped_to_valid_values` | Invalid/negative metrics clamped | `(0, 3, 3)` stored | Pass |
| `test_text_can_be_pasted_and_saved` | Manual text round-trips exactly | Original/edited text correct | Pass |
| `test_saved_campaign_can_be_reopened_and_edited` | Edited copy changes; original preserved | Expected values returned | Pass |
| `test_draft_save_and_load` | Local draft survives save/load | Payload restored | Pass |
| `test_selected_groups_are_associated` | Selected group IDs persist | `[1, 2]` returned | Pass |
| `test_poster_upload_and_persistence_after_restart` | Valid WebP copied and recovered after reconnect | Path resolved; file present | Pass |
| `test_invalid_poster_content_and_paths_are_rejected` | Invalid signature/traversal/text path rejected | All rejected | Pass |
| `test_enhancement_does_not_destroy_original` | Enhancement changes edited copy only | Original unchanged | Pass |
| `test_existing_campaigns_and_groups_remain_intact` | Manual schema is additive | Existing rows unchanged | Pass |
| `test_publishing_requires_explicit_recorded_outcome` | No history until explicit outcome recorded | One row after confirmation | Pass |
| `test_publication_outcome_must_be_explicit` | Blank/unknown outcomes rejected | `ValueError` raised | Pass |
| `test_example_post_uses_safe_enquiry_wording` | Supplied example includes WhatsApp and confirmation/not-guaranteed warnings | All checks passed | Pass |
| `test_mislabelled_poster_is_stored_with_detected_type` | JPEG bytes named `.png` stored with `.jpg` extension | Path resolved and file present | Pass |
| `test_gif_and_bmp_posters_are_supported` | GIF and BMP Desktop posters accepted | Both stored with detected extensions | Pass |
| `test_generation_uses_verified_facts_without_invention` | Only explicitly labelled verified facts appear as verified | Verified title/salary/eligibility included; no invented vacancy | Pass |
| `test_unlabelled_details_are_not_presented_as_verified` | Unlabelled instruction details stay unverified | No false verified claims in post | Pass |
| `test_save_and_reopen_preserve_original_instruction` | Original instruction survives save/reconnect | Original recovered unchanged | Pass |
| `test_save_refuses_to_overwrite_approved_content_without_confirmation` | Approved copy cannot be silently replaced | `PermissionError`; allowed with `confirm_overwrite=True` | Pass |
| `test_queue_excludes_prohibited_and_unknown_groups` | Prohibited/unknown groups are excluded by default | Only eligible group queued | Pass |
| `test_manual_approval_allows_unknown_group_with_review` | Manually approved unknown group is queued for review | Included with review marker | Pass |
| `test_exclude_attempted_groups_across_campaigns` | Previously attempted groups can be excluded | Earlier group omitted | Pass |
| `test_results_require_explicit_outcome_and_retry_resets_failed_group` | Blank outcome rejected; retry resets failed row | `ValueError`; row requeued | Pass |
| `test_recovery_pauses_running_campaign_without_assuming_publication` | Restart recovery pauses interrupted campaign | Status paused; opened row needs review | Pass |
| `test_report_contains_only_recorded_data` | Report built only from stored campaign/queue/results | Stored counts present; no invented totals | Pass |
| `test_existing_campaigns_and_groups_remain_intact` | One-click migration is additive | Existing rows unchanged | Pass |

## Autonomous engine tests

| Test | Expected | Actual | Result |
|---|---|---|---|
| `test_default_settings_keep_autonomous_and_publishing_off` | Master and publishing switches default off | Both `0`; saved values persist | Pass |
| `test_content_is_automatically_approved_when_mandatory_checks_pass` | Verified labelled content is auto-approved | `APPROVED`; all checks pass | Pass |
| `test_unsupported_claims_are_rejected` | Guarantees/invented licences are rejected | `REJECTED` with failed claim check | Pass |
| `test_unlabelled_specific_claims_need_information` | Unverified salary claim needs information | `NEEDS INFORMATION` | Pass |
| `test_duplicate_content_is_rejected` | Identical prior content is rejected | Duplicate check failed | Pass |
| `test_group_selection_classifies_allowed_assisted_and_rejected_destinations` | Allowed, prohibited, unknown and invalid groups are classified separately | Assisted/pending and rejected reasons recorded | Pass |
| `test_no_api_credentials_means_no_authorized_publication` | Missing credentials stop authorized publishing | No rows published; decision recorded | Pass |
| `test_publisher_requires_explicit_group_authorization` | No assumed group API right | `can_publish_group` false | Pass |
| `test_mocked_official_publication_records_confirmed_result` | Mocked Meta id confirms publication | `Published`; no fake browser submission | Pass |
| `test_temporary_failure_is_retried_and_recorded` | HTTP 503 retried then published | Two calls; retry decision logged | Pass |
| `test_restart_recovery_pauses_interrupted_runs` | Interrupted run paused without assumed publication | `Paused`; recovery decision logged | Pass |
| `test_report_records_audit_without_fake_publication` | Report contains stored audit only | `Confirmed published: 0`; decision audit present | Pass |

## Smoke and regression checks

| Check | Expected | Actual | Result |
|---|---|---|---|
| Compile check | All changed Python files compile | No errors | Pass |
| Headless UI startup | Nine notebook tabs render with temporary database | `UI_SMOKE_OK`; tabs including `Autonomous` present | Pass |
| Stale combobox reset | Stale group selection removed after refresh | First valid value selected | Pass |
| CSV-safe helper | Formula-like cells quoted; normal cells unchanged | `'=cmd` and `normal` | Pass |
| Baseline DB integrity | No corruption or FK violations | `INTEGRITY ok`; `FOREIGN_KEY_CHECK []` | Pass |
| Post-migration live DB integrity | Additive one-click and autonomous tables created without changing existing group/campaign data | `INTEGRITY ok`; `FOREIGN_KEY_CHECK []`; 78 groups; 78 group config rows; 1 campaign; 78 one-click queue rows; 21 autonomous settings; 0 confirmed publications | Pass |
| Baseline full suite | Previous suite passes before repair | 38 tests passed | Pass |
| Full manual-publishing integration | All manual components work end-to-end with synthetic data | `MANUAL_FULL_OK`; example loading, Desktop poster picker defaults and filters, poster upload/reuse, save/reopen, original preservation, enhancement, preview, approval gate, prepare, history, metrics and draft restore verified | Pass |
| One-click UI integration | One instruction becomes an approved campaign, queue and assisted session with explicit outcomes | `ONE_CLICK_UI_OK`; generation, approval, canonical Brave URL, published/skipped/failed outcomes, retry, pause/resume/stop, report and history after restart verified | Pass |
| Autonomous UI integration | One instruction becomes a validated autonomous run without fake publication | `AUTONOMOUS_UI_OK`; generation, automatic approval, assisted/rejected classification, zero publications, pause/resume/stop, report and history after restart verified | Pass |
| Hidden-filter group preservation | Saving under an active filter keeps hidden campaign group links | Fixed and verified in manual integration | Pass |
| Final application launch | App stays running after autonomous verification | `APP_ALIVE PID 27808`; post-start DB check passed | Pass |

## Not tested / blocked

- Real Facebook login, group rules, posting and Publish click were not tested for the assisted workflow: no authorised live account was available. Manual and one-click flows intentionally stop before the human Publish click.
- Live Meta Graph API publishing was not tested: no credentials or granted permissions were present. The adapter was tested with mocked responses only, and no deprecated permission or membership-based group-posting right was assumed.
- Real WhatsApp sending was not tested: only a fixed contact link is implemented.
- External AI providers were not tested: no external provider is implemented or configured.
- Encrypted ZIP entries are skipped by code but not covered by an automated test because creation requires a non-standard-library tool.
- Full visual inspection of every dialog, one-click tab state and inline image preview was not performed; headless startup and core flows passed.

## Data safety

Tests used temporary SQLite databases and synthetic fixtures only. No real applicant details, Facebook credentials, cookies, OTPs or API keys were used. Live data was preserved; backups are `backups\audit_20261127_121616`, `backups\oneclick_20261128_022721` and `backups\autonomous_20261128_033717`.
