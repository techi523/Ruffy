# Ruffy Agency Campaign Manager

A local, zero-cost Windows desktop application for preparing Facebook group recruitment campaigns. It keeps data in SQLite, uses a dedicated Brave profile for manual sign-in, and copies text/media to the clipboard for human review. It includes an autonomous local campaign engine for generation, validation, approval, group selection, queueing and reporting. Facebook publishing is automated only through a genuinely authorized Meta integration; otherwise it remains a human action.

## Verified environment

- Tested with Python 3.14.6 on Windows 11.
- Tkinter 8.6 and SQLite 3.50.4.
- No third-party Python packages are required.

## Start the application

```text
run_campaign.bat
```

Or:

```text
python ruffy_campaign_manager.py
```

The app creates `%USERPROFILE%\RuffyAgencyCampaignManager` on first run.

## Run the tests

```text
python -m unittest discover -s tests -v
```

Expected result: 74 tests pass.

## What works

| Area | Status | Notes |
|---|---|---|
| Group tracking | Verified | Add, edit, deactivate, delete with dependency protection, export CSV. |
| Facebook import | Verified | CSV/JSON/HTML/TXT and nested ZIP scanning with previews, dedupe, quality ranking and atomic history. |
| Campaign setup | Verified | Drafts, configuration, media attachment and update-in-place saving. |
| Create & execute | Verified locally | One instruction generates a verified-only post; queue, assisted Brave flow, explicit outcomes, pause/resume/stop/skip/retry, restart recovery and reports are stored in the existing SQLite database. |
| Autonomous | Verified locally | One instruction generates content variations, validates and approves eligible content, selects destinations, builds a queue, records destination reasons, retries temporary authorized API failures and reports results. Assisted destinations remain pending human publication. |
| Publishing setup | Verified | Per-group and bulk permissions, media policy, readiness checks and CSV-safe exports. |
| Content engine | Verified | Ten deterministic verified-only content strategies, scoring, history, metrics and local SVG/HTML posters. |
| Manual publisher | Verified | User-supplied text, one-click Saudi Arabia example post, Desktop poster picker, content-based image detection, original preservation, local drafts, poster reuse, explicit outcomes and real metrics. |
| Assisted launch | Verified locally | Opens a dedicated Brave profile and copies text to the clipboard. The actual human publish step remains outside the app. |

## Create & execute workflow

1. Open **Create & execute** and write the campaign instruction in ordinary language. Label facts that are actually verified, for example `Verified salary: 1200 SAR`, `Verified eligibility: adults with valid travel documents` or `Verified title: Housekeeping assistant`. Unlabelled facts are never presented as verified.
2. Choose a content variation and click **Generate post**. Review the generated text and edit the **Approved copy**. Click **Approve copy** only after checking it.
3. Click **Save draft** to write the campaign to the existing database. The original instruction is preserved; overwriting previously approved content requires confirmation.
4. Optionally upload a Desktop poster or generate a local verified-only SVG poster, then use **Preview**.
5. Configure group selection: all eligible groups, selected groups only, recruitment-friendly groups, or manually approved groups. Set optional posting limits and spacing, and choose whether to exclude previously attempted or prohibited groups. Toggle individual groups where manual approval is required. Excluded groups are listed with reasons.
6. Click **Build queue**, then **Start campaign**. For each group the app opens the canonical Facebook group URL in the dedicated Brave profile, copies the approved text, opens the poster and waits for your manual review. Nothing is submitted by the application.
7. In Brave, review and publish manually. Return to the app and record the real outcome with notes and actual enquiries/applications. Use **Pause**, **Resume**, **Stop**, **Skip current** and **Retry failed** as needed.
8. Use **Generate report** for a record built only from stored data, and **View history** for the Activity log. Campaign state survives restarts; an interrupted run is paused and awaiting confirmation, never assumed published.

## Autonomous workflow

1. Open **Autonomous** and configure **AUTONOMOUS CAMPAIGN SETTINGS**. Autonomous mode is off by default; authorized automatic publishing is also off by default.
2. Write one campaign instruction. Label only facts that are actually verified, for example `Verified salary: 1200 SAR`. The engine never invents employers, salaries, licences, guarantees or success stories.
3. Click **START AUTONOMOUS CAMPAIGN**. The engine generates variations, validates the selected post, approves it only if all mandatory checks pass, attaches a poster, retrieves eligible groups, classifies destinations and builds the queue without a routine manual approval gate.
4. If an official Meta integration is configured and the destination is explicitly authorized, authorized publishing is executed and confirmed from the Meta publication id. Temporary technical failures are retried within configured limits and recorded.
5. Destinations without explicit API authorization are classified as **Pending assisted publication**. They are never submitted by the app; use **Create & execute** to prepare them one at a time in Brave and record the real outcome.
6. Use **Pause**, **Resume**, **Stop** and **Refresh** on the live dashboard. Run state, validation details, destination audit and decision audit survive restarts. An interrupted run is paused without assuming a publication.

See `AUTONOMOUS_CAMPAIGN_GUIDE.md` for the full settings and Meta integration guide.

## Important limits

- The assisted workflow is not a Meta-approved group publishing API. A separate official Meta integration is used only when credentials and destination authorization are genuinely configured.
- No password, OTP, recovery code, cookie or CAPTCHA handling is implemented.
- The app does not scrape joined groups or click Publish.
- External AI, WhatsApp sending, applicant CRM, analytics charts and live Facebook validation are not implemented.
- Unverified vacancy facts are labelled as general recruitment information, not job offers.

## Data locations

- Database: `%USERPROFILE%\RuffyAgencyCampaignManager\ruffy_campaigns.sqlite3`
- Assets: `%USERPROFILE%\RuffyAgencyCampaignManager\CampaignAssets`
- Manual posters: `%USERPROFILE%\RuffyAgencyCampaignManager\CampaignAssets\manual_campaigns`
- Manual draft: `%USERPROFILE%\RuffyAgencyCampaignManager\manual_publisher_draft.json`
- Generated one-click posters: `%USERPROFILE%\RuffyAgencyCampaignManager\CampaignAssets\one_click`
- Generated autonomous posters: `%USERPROFILE%\RuffyAgencyCampaignManager\CampaignAssets\autonomous`
- One-click instruction, approved copy, queue and results: `one_click_campaigns`, `one_click_queue` and `one_click_activity` in the existing SQLite database.
- Autonomous settings, runs, decisions and results: `autonomous_settings`, `autonomous_runs`, `autonomous_decisions` and `autonomous_results` in the existing SQLite database.
- Dedicated Brave profile: `%USERPROFILE%\RuffyAgencyCampaignManager\BraveAutomationProfile`

Back up the database while the application is closed. Protect the Brave profile because it can contain a Facebook login session.

## Documentation

- `INSTALLATION_GUIDE.md` — installation, upgrade and restore instructions.
- `AUTONOMOUS_CAMPAIGN_GUIDE.md` — autonomous settings, validation rules and official Meta integration setup.
- `TEST_REPORT.md` — full automated and smoke test results.
- `SECURITY_AUDIT.md` — static security review and repaired findings.
- `SYSTEM_STATUS.md` — feature classification and current state.
- `TEST_DATA.md` — synthetic fixtures and data handling rules.
- `ARCHITECTURE.md`, `KNOWN_ISSUES.md`, `DEVELOPMENT_ROADMAP.md`, `CHANGELOG.md` — supporting project records.
