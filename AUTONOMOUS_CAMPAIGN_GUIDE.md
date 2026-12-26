# Autonomous Campaign Guide

## What autonomy means in this application

The **Autonomous** tab automates the local campaign pipeline: instruction parsing, content generation, variation selection, validation, automatic approval when every mandatory check passes, poster generation, eligible group retrieval, queue creation, authorized publishing operations, error recovery, audit logging and reporting.

It does **not** mean that the application may bypass Facebook rules, group administrator approval, CAPTCHA, access controls or rate limits. Destinations without a genuinely authorized official integration are classified as **Pending assisted publication** and remain human-published.

## AUTONOMOUS CAMPAIGN SETTINGS

| Setting | Default | Purpose |
|---|---:|---|
| Enable autonomous campaign mode | Off | Master switch. No autonomous run can start while off. |
| Enable automatic content generation | On | Generates verified-only recruitment content from one instruction. |
| Enable automatic content validation | On | Runs mandatory validation checks before approval. |
| Enable automatic content approval when all mandatory checks pass | On | Approves only eligible content; `REJECTED`, `NEEDS INFORMATION` and `NEEDS HUMAN REVIEW` are never auto-approved. |
| Enable automatic group selection | On | Selects groups from the existing imported records. |
| Enable automatic queue creation | On | Builds the one-click queue for the approved campaign. |
| Enable authorized automatic publishing | Off | Allows the official Meta adapter to publish only to explicitly authorized destinations. |
| Enable automatic reporting | On | Writes a Markdown report into `campaign_reports`. |
| Enable error recovery | On | Retries temporary technical failures within configured limits. |
| Enable duplicate prevention | On | Rejects content identical to a previous run. |
| Enable campaign history | On | Preserves runs, decisions, results and linked one-click campaigns. |
| Enable notifications for exceptions | On | Surfaces unresolved failures in the dashboard and report. |
| Enable supported native scheduling | Off | Allows scheduling only where the official Meta integration explicitly supports it. |
| Maximum destinations per campaign | 0 | `0` means no configured limit. |
| Daily posting limit | 0 | Reserved limit label; no posting occurs without an authorized integration. |
| Spacing between authorized publishing operations | 0 | Seconds between authorized API operations. |
| Retry limit for temporary technical failures | 2 | Applied only to retriable API failures. |
| Delay before retrying | 5 | Seconds label for retry handling. |
| Posting schedule | Immediate | Human-readable schedule label. |
| Comma-separated group IDs | blank | Blank means all eligible groups; IDs restrict eligible destinations. |
| Default content variation key | A | Default generated content variation. |

Save settings before starting a run. The master switch and authorized publishing both remain off until an administrator enables them.

## Validation and approval

The engine assigns one of these statuses:

- **APPROVED** — every mandatory check passed. Specific vacancy, employer, salary, benefits, eligibility and deadline claims must be explicitly labelled as verified in the instruction.
- **REJECTED** — unsupported guarantees, invented licences, fabricated success stories, sensitive-data requests or duplicate content were detected.
- **NEEDS INFORMATION** — required contact details are missing or specific claims were supplied without verified labels.
- **NEEDS HUMAN REVIEW** — sensitive/high-risk content is present or automatic approval is disabled.

The engine never invents employers, salaries, benefits, licences, guarantees or success stories. An unlabelled claim is treated as unverified and cannot be auto-approved. The AI cannot approve evidence it fabricated because only administrator-labelled verified facts are accepted as evidence.

## Destination selection

The engine uses the existing imported groups and existing group configuration. It excludes:

- inactive or invalid/non-group Facebook URLs;
- prohibited recruitment destinations;
- unknown or unverified posting permissions;
- groups requiring administrator approval;
- duplicate or previously attempted destinations;
- destinations beyond configured limits.

Every included and excluded destination is written to the destination audit with a reason. Unknown posting permission is never treated as permission.

## Publishing priority

1. **Official Meta publishing integration** — used only when credentials, granted permissions and target destination authorization are all explicitly configured.
2. **Supported native scheduling** — used only by the official Meta integration where it is explicitly supported.
3. **Brave-assisted publishing** — default for all groups without explicit API authorization. The app prepares text and media in the dedicated Brave profile; the administrator publishes manually and records the real result.

No deprecated permission, assumed membership right or browser session is used as an API substitute. No post is reported as published unless a Meta publication id or an explicit human outcome was recorded.

## Official Meta integration setup

The application reads integration settings from environment variables so tokens are not stored in the SQLite database or written to reports.

| Environment variable | Purpose |
|---|---|
| `RUFFY_META_ACCESS_TOKEN` | Access token issued by Meta for your app/account. |
| `RUFFY_META_APP_ID` | Meta app id. |
| `RUFFY_META_GRANTED_PERMISSIONS` | Permissions actually granted, for example `publish_to_groups` or `pages_manage_posts`. |
| `RUFFY_META_AUTHORIZED_GROUP_IDS` | Comma-separated internal group IDs that are explicitly authorized for API posting. |
| `RUFFY_META_AUTHORIZED_PAGE_IDS` | Comma-separated internal page IDs that are explicitly authorized for Page feed publishing. |
| `RUFFY_META_GRAPH_VERSION` | Optional Graph API version; defaults to `v19.0`. |
| `RUFFY_META_SCHEDULE_TIMESTAMP` | Optional Unix timestamp for supported Page scheduling. |

Steps:

1. Create and configure a Meta app in the Meta App Dashboard.
2. Request only the permissions your account genuinely needs and complete Meta App Review/Advanced Access where required.
3. Confirm that the destination is authorized for your app and account. Ordinary group membership is not authorization.
4. Set the environment variables before launching the app.
5. In **AUTONOMOUS CAMPAIGN SETTINGS**, enable authorized automatic publishing.
6. Run a synthetic campaign first. Ensure no synthetic content is sent to a real Facebook destination.

If credentials, granted permissions or destination authorization are missing, the dashboard reports **No official Meta API credentials found** and every eligible destination remains pending assisted publication.

## Live dashboard

The **Autonomous** tab shows:

- current run status and content validation status;
- content checks and evidence;
- destination status, method, attempts and reasons;
- confirmed publications, pending assisted publications, rejected destinations and failures;
- run history;
- the full saved report.

Use **Pause**, **Resume**, **Stop** and **Refresh**. Restart recovery pauses interrupted runs and never assumes that a publication happened.

## Audit and persistence

New additive tables store all autonomous records in the existing database:

- `autonomous_settings`
- `autonomous_runs`
- `autonomous_decisions`
- `autonomous_results`

Reports are saved under `campaign_reports\autonomous_run_*.md`. Generated posters are stored under `%USERPROFILE%\RuffyAgencyCampaignManager\CampaignAssets\autonomous`.

## Verification

```text
python -m unittest discover -s tests -v
```

Expected result: 74 tests pass, including mocked official publishing, explicit authorization checks, retry logging, duplicate prevention, validation approval/rejection, group classification, restart recovery and report integrity. No real Facebook account or live publishing is used in tests.
