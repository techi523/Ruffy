# Installation Guide

## Requirements

- Windows 10 or 11.
- Python 3.10 or newer with Tkinter (included in standard Windows Python installers).
- Brave Browser for assisted publishing. The app still starts if Brave is not installed.
- No `pip install` step is required; all runtime code uses the Python standard library.

## Fresh Installation

1. Copy this project folder to a location such as `Desktop\RuffyCampaignManager`.
2. Double-click `run_campaign.bat`.
3. The app creates `%USERPROFILE%\RuffyAgencyCampaignManager` and `ruffy_campaigns.sqlite3` on first run.
4. Add groups manually or open the `Facebook import` tab and choose an export file/ZIP.
5. For publishing, click `Set up / open dedicated Brave profile` and sign in to Facebook manually in that window.
6. Use the `Create & execute` tab: write an instruction, generate and approve a post, build a queue, then start the assisted Brave workflow.

## Upgrading From the Previous Version

1. Close the running campaign manager.
2. For this version, confirm the pre-audit backup in `backups\audit_20261127_121616`, or create your own copy of the current source files and database. Earlier backups remain in `backups\manual_20261127_102652` and `backups\baseline_20261127_043734`. Confirm or create a backup of:
   - `ruffy_campaign_manager.py`
   - `README.txt`
   - `run_campaign.bat`
   - `group_tracker_template.csv`
   - `one_click_campaign.py`
   - `autonomous_campaign.py`
   - `tests\test_one_click_campaign.py`
   - `tests\test_autonomous_campaign.py`

- `tests\test_autonomous_campaign.py`

   - `%USERPROFILE%\RuffyAgencyCampaignManager\ruffy_campaigns.sqlite3`
3. Replace the project files with the new version, keeping the `backups` folder if present.
4. Start the app. The database migration is automatic and additive; no existing group, campaign or activity row is deleted.

## Running Tests

Double-click `run_tests.bat`, or open a command prompt in the project folder and run:

```text
python -m unittest discover -s tests -v
```

Expected result: 74 tests pass.

## Backup and Restore

Back up while the application is closed:

```text
copy "%USERPROFILE%\RuffyAgencyCampaignManager\ruffy_campaigns.sqlite3" "your-backup-folder\"
```

Restore:

1. Close the application.
2. Copy the backup over `ruffy_campaigns.sqlite3`.
3. Restart the application.

The Brave profile is separate from the database. Back it up only if you intentionally want to preserve the manual Facebook login session, and protect it carefully.

## Files Added in This Version

- `facebook_import.py`
- `publishing.py`
- `content_engine.py`
- `manual_publisher.py`
- `one_click_campaign.py`
- `autonomous_campaign.py`
- `AUTONOMOUS_CAMPAIGN_GUIDE.md`
- `tests\test_facebook_import.py`
- `tests\test_publishing.py`
- `tests\test_content_engine.py`
- `tests\test_manual_publisher.py`
- `tests\test_one_click_campaign.py`
- `run_tests.bat`
- `PROJECT_STATUS.md`, `ARCHITECTURE.md`, `DEVELOPMENT_ROADMAP.md`, `CHANGELOG.md`, `TEST_REPORT.md`, `SECURITY.md`, `INSTALLATION_GUIDE.md`, `KNOWN_ISSUES.md`
- `README.md`, `SECURITY_AUDIT.md`, `SYSTEM_STATUS.md`, `TEST_DATA.md`
