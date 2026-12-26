# Development Roadmap

Last updated: 2026-11-27

## Phase 1 — Existing system inspection and preservation — Complete

- Inspected all four original files and the runtime SQLite database.
- Identified working, partial, broken and missing features.
- Backed up source and database before modification.
- Preserved the single-file stdlib Tkinter architecture.

## Phase 2 — Facebook ZIP import — Complete

- Direct ZIP upload and in-memory processing.
- CSV, JSON, HTML, HTM, TXT and nested ZIP parsing.
- URL validation, group ID extraction and canonical URLs.
- Duplicate detection against existing records and within a batch.
- Preview and explicit confirmation before import.
- Import batches, row-level history, warnings, unsupported file reporting and CSV export.
- ZIP quality-ranking section, completeness scoring, sorting and high-quality-only import.
- Campaign poster/video attachment, per-group publishing configuration, bulk setup and readiness table.
- Assisted posting preparation with manual upload; no automated Publish clicks.
- Verified-only recruitment content engine with ten strategies, group suitability, explainable scoring, poster export, approval workflow and outcomes learning.
- Manual Campaign Publisher with user-supplied text/posters, local drafts, original preservation, deterministic local enhancements, group selection, exact preview, assisted preparation and explicit outcome/metrics recording.
- Automated tests and smoke tests.

## Phase 3 — Group intelligence — Pending

- Search, filter and sort in the Groups tab.
- Manual categorisation and status tracking.
- Relevance scoring with explanations.
- Import history filters and group performance fields.
- CSV export of enriched group data.

## Phase 4 — Campaign management — Pending

- Extended campaign fields: country, category, vacancy reference, verified employer/partner, dates and status.
- Advertisement variants and approval workflow.
- Campaign-specific group selection.
- Assisted publishing queue improvements.

## Phase 5 — WhatsApp and applicants — Pending

- Integration with the existing WhatsApp Business workflow where technically supported.
- Applicant capture, consent, screening, human handover and status updates.
- Role-based access and audit trail for sensitive applicant changes.

## Phase 6 — Analytics and AI — Pending

- Verified campaign/groups/applicant metrics and charts.
- Source attribution and conversion reporting.
- Optional local AI provider configuration.
- Permission-controlled AI assistant with human authorisation for consequential actions.

## Phase 7 — Advanced automation — Pending

- Scheduler, reminders, approval queues and failure monitoring.
- Enable/disable controls, execution history and error reporting.

## Phase 8 — Production readiness — Pending

- Security audit, backup/recovery verification, packaging, installation testing and user acceptance testing.

## Required Documents

`PROJECT_STATUS.md`, `ARCHITECTURE.md`, `DEVELOPMENT_ROADMAP.md`, `CHANGELOG.md`, `TEST_REPORT.md`, `SECURITY.md`, `INSTALLATION_GUIDE.md`, `KNOWN_ISSUES.md` are maintained in the project root.
