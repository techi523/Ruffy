RUFFY AGENCY RECRUITMENT CAMPAIGN MANAGER
=========================================

Windows 10/11 | Python 3.10+ | Brave Browser | Zero-cost local application

WHAT IT DOES
- Keeps a local list of Facebook groups you have joined or discovered.
- Imports Facebook export ZIP files directly, plus CSV, JSON, HTML and TXT exports.
- Previews candidates before import and records duplicates, invalid records and unsupported files.
- Exports group lists, activity logs and full import history as CSV.
- Stores recruitment campaign drafts locally.
- Provides a Manual Campaign Publisher for your own text/posters, with optional local enhancement and explicit human confirmation.
- Provides a "Create & execute" workflow: one instruction generates a verified-only post, a group queue and an assisted Brave publishing session with explicit human outcomes.
- Provides an "Autonomous" workflow: one instruction generates variations, validates and approves eligible content, selects destinations, builds a queue, classifies assisted destinations, retries authorized API failures and writes a full audit report.
- Opens Facebook groups in a dedicated Ruffy Brave profile, separate from your everyday Brave profile.
- Copies the advert to your clipboard for you to review and paste.
- Records whether a post was published, pending admin approval, declined, skipped, or prohibited.

IMPORTANT LIMITATIONS
The assisted workflow is not a Facebook-approved group-publishing API. The optional official Meta integration is used only when credentials and destination authorization are genuinely configured.
It does NOT enter your password, copy cookies from your normal Brave profile, scrape your joined groups, bypass group rules,
or automatically click Publish. Meta does not provide ordinary third-party apps with a supported API
for automatically publishing into groups you merely joined. Do not use it to mass-post repetitive adverts.

FIRST RUN
1. Install Python 3 from https://www.python.org/downloads/windows/
   During installation, enable "Add python.exe to PATH".
2. Extract this folder to a location such as Desktop\RuffyCampaignManager.
3. Double-click run_campaign.bat.
4. Add joined Facebook group URLs in the Groups tab, or use the Facebook import tab.
5. Create a campaign in the Campaigns tab. The starter advert is an expression of interest,
   not a confirmed vacancy. Replace it only with verified vacancy details.
6. In Prepare & publish, click "Set up / open dedicated Brave profile".
   Brave opens a separate profile stored at:
   %USERPROFILE%\RuffyAgencyCampaignManager\BraveAutomationProfile
7. Sign in to Facebook manually in that dedicated Brave window. This sign-in is kept in that profile.
8. Select a campaign and group, then click "Open group + copy advert". Brave opens the group and the advert is copied to your clipboard.
9. Review the group rules, paste the copied text into Facebook and publish only if permitted.
10. Record the result.

FACEBOOK ZIP IMPORT
1. Open the "Facebook import" tab.
2. Click "Choose file / ZIP and preview".
3. Select a Facebook ZIP export or an individual CSV, JSON, HTML or TXT file.
4. Review the preview. It shows records to import, duplicates, invalid records, unsupported files and warnings.
5. Click "Confirm import" only when the preview looks correct.
6. Use "Export history CSV" to save a full audit of every scanned row.

Supported inside ZIP files:
- CSV, JSON, HTML, HTM and TXT files, including nested ZIP files up to two levels.
- Common group names, group URLs, group IDs, permission/status and notes/description fields.
- Facebook URLs on www, web, m and mbasic hosts, with or without query strings.

The importer:
- reads archives in memory and never extracts files to disk;
- rejects path traversal, absolute paths, encrypted entries, symbolic links and oversized members;
- validates that the URL is a Facebook group URL;
- deduplicates against the existing tracker and within the same import;
- reports missing names as "Name not available in export" instead of inventing details;
- does not claim membership counts, activity levels or admin permissions that are not in the export.

If an archive contains no supported group data, the application reports that rather than creating records.

HIGH-QUALITY ZIP SECTION
The "Add data as ZIP" section ranks scanned records before import:
1. Click "Choose ZIP file" to scan a Facebook ZIP directly.
2. Click "Sort by quality" at any time to re-rank the current scan.
3. Use "Minimum score" and "Only usable" to control what is shown.
4. Click "Import high-quality only" to import records at or above the minimum score. Lower-scoring valid records are recorded as "skip" in the import history.

The quality score measures data completeness only, not recruitment suitability:
- Valid Facebook group URL: 25 points.
- Group name present: 20 points.
- Group ID present in the export: 15 points; ID derived from a numeric URL: 10 points.
- Permission/status: up to 20 points depending on whether it is allowed, approval-required or restricted.
- Notes/description present: 10 points.
- Structured source: 10 points for CSV/JSON, 6 for HTML, 4 for TXT.

Bands: High (75+), Usable (60-74), Review (40-59), Low (below 40). Duplicates and invalid records are always ranked after usable records. Missing information is shown as unknown; no membership counts, activity levels or engagement figures are invented.

CAMPAIGN MEDIA AND GROUP SETUP
1. In Campaigns, enter the target country, category, vacancy reference, dates, approval and status, then save the campaign.
2. With a saved campaign selected, use "Attach poster" or "Attach video". Media is copied into `RuffyAgencyCampaignManager\CampaignAssets`; originals are not modified.
3. Supported posters: PNG, JPG/JPEG, GIF, WEBP, BMP. Supported videos: MP4, MOV, WEBM, AVI, MKV, M4V. Maximum size: 250 MB.
4. In "Prepare & publish", use "Configure selected group" or "Bulk configure all groups" to set enabled status, posting permission, admin approval, category, country, expected media and notes for every available group.
5. The readiness table shows Ready, Approval required, Needs permission, Needs asset, Restricted or Disabled. Readiness checks the group setup and the selected campaign's approval/media.
6. "Prepare selected group" or "Prepare next ready group" opens the group in the dedicated Brave profile, copies the advert and opens the attached media for manual upload.

This is assisted publishing, not automatic posting. Facebook groups do not provide a safe supported way for third-party tools to click Publish, handle approvals or bypass group rules. No passwords, cookies, CAPTCHA handling or background posting are used.

CONTENT ENGINE
The "Content engine" tab generates ten genuinely different approaches: direct announcement, opportunity ad, eligibility explanation, FAQ, trust/process, authorised success-story guidance, education, short Facebook post, poster caption and follow-up reminder.

1. Enter verified vacancy details: title, category, destination, salary, benefits, eligibility, employer, deadline and source. Tick "Vacancy details verified" only when those facts are checked.
2. Select target groups and click "Assess selected groups". The tool reads group name, notes and recorded permissions only; it does not invent activity or membership numbers. Groups with no-recruitment rules are skipped.
3. Click "Generate" or "Generate all strategies". Variants are listed and can be edited before approval.
4. The quality panel explains headline, relevance, clarity, accuracy, trust, readability, WhatsApp CTA, group suitability and vacancy compliance. The score is not a prediction of engagement.
5. Approve, reject, add a reminder and "Save to history". Record publication status and real enquiries/applications/qualified applications afterwards.
6. Recommendations require at least three published items with qualified applications before naming a best approach.
7. Posters are generated as SVG and HTML with Bold, Clean and Compact layouts. Export SVG for conversion to a Facebook-friendly raster image if needed.

The WhatsApp contact is fixed to +254788855407 / https://wa.me/254788855407. No post contains invented vacancies, employers, salaries, benefits, deadlines or guarantees. Unverified campaigns are labelled general recruitment information, not job offers.

MANUAL CAMPAIGN PUBLISHER
The "Manual publisher" tab is for recruitment posts and posters you already have. It does not generate vacancy claims from the internet or replace the Content engine.

1. Paste or type your own post into the "Edited content" box. The saved original is kept on the "Original content" tab and can be restored.
   Tip: click "Load example" to insert the supplied Saudi Arabia enquiry template as a starting point. Verify every detail before saving or preparing.
2. Give the campaign a title and click "Save campaign". A local draft is also auto-saved to `%USERPROFILE%\RuffyAgencyCampaignManager\manual_publisher_draft.json`.
3. Optionally choose a local enhancement such as readability, shorter version, stronger opening, community adaptation or alternative versions. Enhancements update the edited copy only; they never overwrite the original.
4. Click "Upload from Desktop" to choose a PNG, JPG/JPEG, GIF, BMP or WEBP poster up to 25 MB, or reuse a poster from an earlier manual campaign. The stored file type is detected from the image contents, so mislabelled files are handled. "Open poster" opens the stored image with your default Windows viewer if inline preview is unavailable.
5. Filter and select groups. Permission rules are shown, prohibited groups are excluded by default, and "UNKNOWN — verify" means you must confirm with the group admin before publishing.
6. Click "Preview" to review the exact text and poster. Mark the campaign as Approved only when you have checked it.
7. Click "Prepare publishing" to open selected groups in the dedicated Brave profile and copy the text. Paste and publish manually; the app does not click Publish.
8. Use "Record publication" to record the real result, then "Update metrics" with actual enquiries, applications and qualified applications.

The WhatsApp contact used by manual enhancements is +254788855407 / https://wa.me/254788855407. Enhancements are deterministic local formatting/clarity changes, not an external AI service, and they do not invent employers, salaries, benefits, deadlines or guarantees.

CREATE & EXECUTE CAMPAIGN
The "Create & execute" tab turns one written instruction into a reviewable recruitment post and an assisted group queue.

1. Type the instruction in plain language. Only facts you explicitly label as verified, for example "Verified salary: 1200 SAR", are presented as verified. Unlabelled details stay unverified.
2. Select a content variation and click "Generate post". Edit the "Approved copy" and click "Approve copy". Save the draft; the original instruction is never overwritten, and replacing approved copy needs confirmation.
3. Upload a Desktop poster or generate a local SVG poster, then click "Preview".
4. Choose all eligible groups, selected groups only, recruitment-friendly groups or manually approved groups. Set optional limits and spacing. Toggle individual groups only after manual review. Prohibited and unknown-permission groups are excluded by default and exclusions are shown with reasons.
5. Click "Build queue", then "Start campaign". The app opens the canonical group URL in the dedicated Brave profile, copies the approved text, opens the poster and waits. You must publish manually in Brave.
6. Record the actual result and actual enquiry/application numbers. Use Pause, Resume, Stop, Skip current and Retry failed as needed. Generate report writes a record from stored data only; View history opens the Activity log.
7. If the app is restarted during a run, the campaign is paused and opened groups are marked for review. No post is assumed published.

AUTONOMOUS CAMPAIGN
The "Autonomous" tab configures AUTONOMOUS CAMPAIGN SETTINGS and runs one instruction end to end locally.
Autonomous mode and authorized automatic publishing are both OFF by default.

1. Label verified facts in the instruction. The engine never invents employers, salaries, licences, guarantees or success stories.
2. Click "START AUTONOMOUS CAMPAIGN". The engine generates variations, validates, approves only when all mandatory checks pass, attaches a poster, selects eligible groups and builds the queue.
3. Destinations with an explicitly configured and authorized Meta integration are published through the official API and confirmed by the returned publication id. Temporary technical failures are retried within configured limits.
4. All other destinations are classified as "Pending assisted publication". They are never submitted automatically; use "Create & execute" to prepare them one at a time in Brave and record real outcomes.
5. Pause, Resume, Stop and Refresh control the run. Runs, validation checks, destination reasons, decisions and reports survive restarts.
6. See AUTONOMOUS_CAMPAIGN_GUIDE.md for settings and official Meta integration setup.

BRAVE PROFILE
The app launches Brave with a dedicated Ruffy profile folder. It does not read or copy cookies from
your normal Brave profile. Sign in manually to Facebook in the dedicated Brave window once. Keep the
dedicated Brave window closed before moving or deleting its profile folder. Do not use the same
profile simultaneously in another browser process. The profile folder contains your Facebook login
session; protect your Windows account and do not share that folder.

DATA AND PRIVACY
The app stores its database in:
%USERPROFILE%\RuffyAgencyCampaignManager\ruffy_campaigns.sqlite3
It does not send your data to a server. Back up this folder if you want to preserve campaign records.
Manual publisher drafts are stored in `%USERPROFILE%\RuffyAgencyCampaignManager\manual_publisher_draft.json`; uploaded posters are copied into `%USERPROFILE%\RuffyAgencyCampaignManager\CampaignAssets\manual_campaigns`. One-click campaigns, queues, results and administrative actions are stored in the same SQLite database in `one_click_campaigns`, `one_click_queue` and `one_click_activity`; generated SVG posters are in `CampaignAssets\one_click`.
A pre-upgrade backup is stored in backups\baseline_ timestamp inside this folder.

CSV IMPORT FORMAT
Basic headers: name,url,permission,notes
Extended headers: name,url,permission,notes,source,facebook_group_id
Example:
Kenya Jobs Group,https://www.facebook.com/groups/example,Unverified,Check group rules first,manual,

RUNNING TESTS
Double-click run_tests.bat, or run:
python -m unittest discover -s tests -v
Expected result: 74 tests pass.

SECURITY
Never enter your Facebook password, OTP, recovery code, or session cookies into this app or a third-party bot.
Do not advertise unverified vacancies, salaries, employers, visas, benefits or guarantees.
Obtain consent before sharing applicant details with the licensed recruitment partner.
