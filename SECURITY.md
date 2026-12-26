# Security

Last updated: 2026-11-27

## Implemented Controls

### Facebook import
- Archives are opened with Python `zipfile` and read in memory; nothing is extracted to disk.
- Absolute paths, drive-letter paths, `..` traversal and unsafe member names are skipped with warnings.
- Encrypted entries and symbolic links are skipped.
- Limits enforced: 200 MB input file, 5,000 entries, 80 MB per member, 750 MB total uncompressed and nested ZIP depth 2.
- Unsupported file types are reported, not executed or parsed.
- UTF-8 with cp1252 fallback is used; no external parser or network service is contacted.
- Group URLs must use a Facebook host and a `/groups/` path.
- Missing names/IDs are reported explicitly rather than fabricated.
- Import requires explicit user confirmation.
- SHA-256 and row-level outcomes are recorded in `import_batches` / `import_rows`.
- Quality scores use only available export fields and are labelled as completeness, not engagement or recruitment suitability.
- Campaign media is copied into a local assets folder and opened for manual upload; the app never clicks Publish or uploads media itself.
- Group configuration stores no Facebook credentials, cookies or session tokens.
- Content generation uses only fields the user marks verified; unverified facts are labelled unknown or omitted.
- Content quality scores are explainable local checks, not engagement predictions or guarantees.
- Recommendations require real recorded outcomes before naming a best-performing approach.
- Manual Campaign Publisher stores the original pasted text separately from edited/enhanced text.
- Manual publisher enhancements are deterministic local formatting/clarity actions; no external AI provider is contacted and no vacancy facts are invented.
- Manual publisher posters are extension/size validated, copied into `CampaignAssets\manual_campaigns` and referenced by safe relative paths only.
- Manual publisher group selection reuses recorded permissions and excludes prohibited groups by default; unknown permissions remain visibly labelled.
- Manual publisher preparation copies text/media and opens groups for human review; publication is recorded only after the user confirms the outcome.

### Application
- SQLite parameters are used for all writes.
- Foreign keys are enabled.
- No passwords, OTPs, session cookies or API keys are stored in the database or source.
- Brave uses a dedicated profile at `%USERPROFILE%\RuffyAgencyCampaignManager\BraveAutomationProfile`.
- The app performs no automated clicks, CAPTCHA handling or background posting.
- The database is local-only; the import engine makes no outbound requests.

## Data Protection Notes

- The database may contain group names, URLs, notes, campaigns and publication outcomes. Treat it as confidential.
- Applicant data is not yet stored by this version. When added, consent, retention and role-based access controls are required.
- A pre-upgrade backup exists at `backups\baseline_20261127_043734`; manual-publisher pre-change backup is at `backups\manual_20261127_102652`.
- To back up: copy `ruffy_campaigns.sqlite3`, `manual_publisher_draft.json` and `CampaignAssets\manual_campaigns` while the application is closed.
- To restore: close the application, replace the database file with the backup, then restart.
- Do not share the Brave profile folder; it contains a Facebook login session for that profile.

## Status of Planned Controls

| Control | Status |
|---|---|
| Role-based access control | Not implemented |
| Sensitive-change audit trail beyond import history | Not implemented |
| Data retention policy enforcement | Not implemented |
| Controlled applicant export/delete workflow | Not implemented |
| Automated backup scheduler | Not implemented |

## Residual Risks

- A user can still paste an incorrect or unverified group URL; manual review remains required.
- Name-based duplicate matching can produce false positives when two groups share a generic name; URL and numeric ID matches are preferred.
- The dedicated Brave profile must be protected at the Windows account level.
- Local SQLite files are not encrypted at rest.
