# Known Issues

Last updated: 2026-11-28

| Issue | Status | Impact | Planned resolution |
|---|---|---|---|
| Automatic posting to arbitrary Facebook groups is intentionally not implemented | By design | Assisted destinations require a human to paste text and upload media manually | Add only through officially authorized Meta integrations with explicit destination permission |
| Generated posters are SVG/HTML | By design | SVG may need conversion to PNG/JPG for some Facebook upload flows | Use a local converter or browser screenshot before attaching to a campaign |
| Manual publisher inline poster preview may not render all JPG/WebP files in Tkinter | By design/fallback | Use `Open poster` to view the stored image in the default Windows viewer | Keep the open-in-viewer fallback and optionally add a browser-based preview later |
| Manual publisher enhancements are deterministic, not provider-backed AI | By design | Users wanting model-generated copy must edit manually or use the Content engine | Add optional local-first AI provider in Phase 6 with human authorisation |
| One-click queue execution requires a human at each group | By design | The app opens Brave, copies text and opens media, but the user must review and publish manually; no unattended mass posting is supported | Keep explicit human review and outcome recording |
| One-click generation is deterministic and verified-only | By design | Users must supply labelled verified facts; no internet research or invented vacancy details are added | Add optional provider-backed research only with human authorisation and source checks |
| No real campaign performance data exists yet | Open | Recommendations correctly refuse to name a winning approach | Record publication outcomes and real enquiry/application counts over time |
| Quality score measures completeness only | By design | A complete record may not be suitable for a particular recruitment campaign | Phase 3 relevance scoring will add campaign-specific suitability |
| Preview quality reasons are not manually editable | Open | A user cannot override a low score before high-quality-only import | Add manual quality override in a later iteration |
| No real Facebook export archive was available for testing | Open | Parsers were tested with synthetic archives based on common export shapes; unusual exports may need parser adjustments | Add field mappings when real sample exports are supplied |
| Encrypted ZIP entries are skipped | By design | Password-protected archives will not import their contents | Report clearly in preview warnings; no password handling will be added |
| Preview does not allow per-row editing before commit | Open | Invalid or misnamed records cannot be corrected inside the preview dialog | Add editable preview in a later iteration |
| Name-based duplicate matching may produce false positives | Open | Two unrelated groups with the same generic name may be marked duplicate | URL and numeric ID matches take priority; add manual override later |
| No full group intelligence dashboard or deeper relevance scoring | Partial | Basic allowed/relevance checks exist; search, filters, status tracking and richer scoring remain incomplete | Implement in Phase 3 |
| No applicant database or WhatsApp workflow | Not implemented | Phases 5 requirements are incomplete | Implement in Phase 5 with consent and human review |
| No AI provider configuration or AI assistant | Not implemented | AI requirements are incomplete | Implement optional local-first AI in Phase 6 |
| No analytics charts or campaign comparison | Not implemented | Performance requirements are incomplete | Implement from actual recorded data in Phase 6 |
| Autonomous engine is deterministic and local-only | By design | It automates generation, validation, approval, selection, queueing and reporting, but official publishing needs real Meta credentials and assisted publishing needs a human | Add optional provider-backed research only with human authorisation and source checks |
| No role-based access control | Not implemented | All local users of the Windows account can access the app data | Implement in Phase 8 |
| Brave executable discovery checks common install paths only | Open | Custom Brave installs may require manual configuration | Add PATH/custom path setting in a future milestone |
| Local SQLite database is not encrypted at rest | Open | Anyone with Windows account access can read the database file | Protect the account and backup location; consider encryption in Phase 8 |

No known data-loss issue was found in the Phase 2, quality-ranking, publishing, content, manual-publisher, one-click or autonomous migrations. All schema changes are additive. Quality-ranking backup: `backups\quality_20261127_052142`. Publishing backup: `backups\publishing_20261127_063237`. Content backup: `backups\content_20261127_084056`. Manual publisher backup: `backups\manual_20261127_102652`. One-click backup: `backups\oneclick_20261128_022721`. Autonomous backup: `backups\autonomous_20261128_033717`.
