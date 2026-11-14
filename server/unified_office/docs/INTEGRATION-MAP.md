# Integration map and source selection

| Area | Keep from Frappe Suite | Candidate upstream code | Integration decision | Important limitation |
|---|---|---|---|---|
| App shell | Frappe routing/session/permissions | Frappe UI | Native Vue app shell | Theme tokens must be unified |
| Rich Writer | Existing Writer data/API where useful | Umo; Casual Docs; OpenDoc; GenOffice | Umo for rich-content pages; benchmark Casual Docs/OpenDoc/GenOffice for DOCX | Umo is not a DOCX fidelity engine |
| Sheets | Existing Sheets models/collab if suitable | Univer; Casual Sheets/OpenCalc; GenOffice | Univer UI/SDK candidate; specialist file engine behind adapter | OSS Univer snapshot is not XLSX import/export |
| Slides | Existing Slides if usable | Casual Slides; GenOffice | Reuse editor/features, verify maturity and PPTX fidelity | Collaboration/maturity need tests |
| Canvas/knowledge | Frappe workspace/permissions | BlockSuite (AFFiNE ecosystem) | Optional editor module | Do not copy whole AFFiNE app; inspect MPL/file licenses |
| PDF | Drive file access and metadata | GenOffice PDFium pipeline; PDF.js viewer; OpenSeal; pyHanko | Separate PDF processing/signing adapters | Casual PDF repository is not a ready full editor |
| Mail | Frappe Mail/JMAP | GenOffice AI patterns | Retain Frappe Mail; integrate attachments and AI | Do not make second mail client/server |
| Drive | Frappe Drive | GenOffice file processing; native sync patterns | Retain Drive as source of truth | Every editor must save revisions through Drive |
| Calendar | Frappe Calendar | AI scheduling patterns | Retain Calendar | Do not create second calendar DB |
| Meet | Frappe Meet | Transcription/summarization adapters | Retain Meet | Do not duplicate conferencing stack |
| Desktop | Shared frontend and Frappe APIs | Tauri 2; Casual Desktop; GenOffice local engines | Tauri wrapper around shared Vue app | Secure login, sync and file associations remain work |
| Mobile | Shared frontend and APIs | Capacitor 8 | Capacitor wrapper around shared responsive app | Native plugins/push/offline remain work |
| Signing | Frappe users/workflows/Drive | OpenSeal + pyHanko | Dedicated signing service + native Frappe UI | Do not enable signing until security review |

## Suggested priority
1. Frappe shell and shared file/document contract.
2. Umo rich-content module and the existing Writer comparison benchmark.
3. Univer integration spike and spreadsheet file-format engine spike.
4. Slides and PDF/Sign.
5. Desktop/mobile wrappers.
6. Optional BlockSuite knowledge/canvas workspace.
7. Cross-app AI operations.

## Extraction means
- Prefer direct dependency or package use for maintained libraries.
- Vendor code only when the upstream structure/license requires it and the team can preserve notices and upstream diffs.
- Keep specialist processes as services when they need Rust, Node, Electron or separate security boundaries.
- Do not fork all of AFFiNE or GenOffice merely to obtain one editor/engine.
