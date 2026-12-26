# Test Data

All automated and smoke-test data used in this audit is synthetic. No real applicant information, Facebook credentials, cookies, OTPs, API keys or live session data were used or stored.

## Synthetic group records

Tests use local temporary SQLite databases and invented Facebook group URLs such as:

- `https://www.facebook.com/groups/111`
- `https://www.facebook.com/groups/222`
- `https://www.facebook.com/groups/999901`

Names such as `Kenya Jobs`, `Group A`, `Smoke Jobs Group` and `Notification Group` are fixtures. They are not records from a real Facebook account.

## Synthetic campaign and content records

- Campaign titles: `Test`, `Manual`, `Poster campaign`, `Smoke campaign`.
- Advert text is short local fixture content, for example `Advert`, `Line one`, `First version`.
- The `Load example` template is user-supplied example wording about Saudi Arabia enquiries. It contains no verified vacancy claims and explicitly states that details must be confirmed and placement is not guaranteed.
- Vacancy fields are either empty or obvious test values such as `Housekeeper`, `SR 3000`, `Saudi Arabia` and `2026-12-31`.
- Metrics are invented counts such as `(4, 2, 1)` and are used only to verify storage, clamping and recommendation thresholds.

## Synthetic one-click campaign records

- Test instructions are short local strings such as `Housekeeping assistant in Saudi Arabia for adults with valid travel documents. Verified title: Housekeeping assistant. Verified salary: 1200 SAR. Verified eligibility: adults with valid travel documents.` Unlabelled salary/city details are used only to confirm they are not promoted as verified facts.
- Test group IDs are synthetic (`1001`, `1002`, `1003`, `7001`, `7002`, `7003`) with invented Facebook URLs. Permission fixtures are `Posting allowed`, `No recruitment posts` and `Unverified`.
- Campaign titles include `One-click campaign` and `Verified campaign`; outcomes are fixture values `published`, `skipped`, `failed` and `prohibited`.
- One-click posters are small locally generated SVG/header fixtures. No real image, applicant document or employer material is used.
- Restart-recovery tests close and reopen a temporary SQLite database; no live campaign was started or assumed published.

## Synthetic autonomous campaign records

- Autonomous tests use verified-label instructions such as `Verified title: Housekeeping assistant`, `Verified salary: 1200 SAR` and `Verified eligibility: adults with valid travel documents`. No employer, licence or success story is invented.
- Test group IDs include `2001` and `2002` with synthetic Facebook URLs and permissions `Posting allowed` and `No recruitment posts`.
- Official Meta responses are mocked in memory with publication ids such as `12345` and `999`. No token, app id or target group was sent to Meta during tests.
- Temporary failure tests raise a synthetic HTTP 503 from a fake opener to verify retry logging.
- Autonomous UI smoke writes posters/reports to temporary folders and restores all Meta environment variables after the check.

## Synthetic archives

ZIP tests build archives in memory with `zipfile.ZipFile(io.BytesIO())`. They contain small CSV, JSON, HTML and TXT fixtures, a nested ZIP, an unsafe `../evil.csv` path and a deliberately oversized member test using a patched limit.

## Synthetic media

Image tests write only small header payloads:

- PNG: `b"\x89PNG\r\n\x1a\n" + payload`
- WebP: `b"RIFF" + four zero bytes + b"WEBPVP8 "`
- Invalid media: plain text with an image extension, used to confirm rejection.

These fixtures verify extension/header consistency and path containment. They are not real photos or job posters.

## Live data

The live database at `%USERPROFILE%\RuffyAgencyCampaignManager\ruffy_campaigns.sqlite3` was preserved. Its 78 existing imported group rows were not used as test input, deleted or rewritten. Pre-change copies are stored in `backups\audit_20261127_121616`, `backups\oneclick_20261128_022721` and `backups\autonomous_20261128_033717`. After the final app start, `INTEGRITY ok`, `FOREIGN_KEY_CHECK []`, 78 groups, three additive one-click tables and four additive autonomous tables were confirmed.

## Contact details

The app's WhatsApp contact is a configured business contact in source and user documentation: `+254788855407` / `https://wa.me/254788855407`. This was not used to send test messages.
