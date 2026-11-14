# Reuse-first integration map (updated 2026-11-14)

| Suite app | Keep from Frappe Suite | Extract/adapt from other source | Integration shape | New code only for verified gaps |
|---|---|---|---|---|
| Shared shell | SuiteLayout, router, registry, session, Frappe UI, launcher | Casual Office design tokens selectively | Native Suite routes + same-origin editor elements | New registry entries and shared editor-host contract |
| Drive | `suite/drive/**`, Drive File permissions/storage/activity/version APIs | GenOffice safe file parsing/preview; format inspection | Extend existing Drive actions/previews | Missing format reports / editor adapters |
| Writer | `suite/writer/**`, Writer Document/versions/collab | Casual Docs DOCX editor+core; GenOffice DOCX ops; OpenDoc validator | React editor element inside existing Vue Writer route | Frappe FileSource and version adapter, only missing Word capabilities |
| Sheets | `suite/sheets/**`, Sheet/Sheet Snapshot/op-log | Casual Sheets full `apps/web` and Univer 0.25 fork; GenOffice XLSX ops; OpenCalc validator | Isolated editor bundle in existing Sheets route | Host adapter, conversion and compatibility tests |
| Slides | `suite/slides/**` and route | Casual Slides full UI/PPTX pipeline; OpenPresent validator | Isolated editor bundle in existing Slides route | Host adapter and missing PowerPoint features |
| PDF | Drive/preview/download/versioning | GenOffice PDF app; PDF rendering/OCR engine; OpenSeal field APIs | New PDF Studio route | Verified page edit/redact/OCR gaps only |
| Sign | Frappe user/role/Drive/notifications | OpenSeal Rust signing/workflow/verification; Casual Docs visual field UX | New Sign route + isolated signing service | Frappe envelope UI, policies and audit presentation |
| Mail | Frappe Mail + JMAP | GenOffice email AI operations selectively | Add contextual actions | AI email actions only |
| Calendar | Frappe Calendar | AI scheduling patterns | Existing app integrations | Missing scheduling automation only |
| Meet | Frappe Meet/WebRTC | GenOffice agent patterns + transcription stack if selected | Existing app integrations | Transcription/action item workflow only |
| Pages/Notes | Suite shell, Frappe permissions and Drive | Umo Vue editor | Native Vue route | Frappe document adapter only |
| Canvas/Knowledge | Suite shell and Frappe permission layer | BlockSuite from AFFiNE ecosystem | Isolated block editor element | Frappe persistence/permissions adapter |
| Desktop | Suite web app/API | Casual Desktop Tauri shell/native commands | Same Suite UI inside Tauri | Auth, server selection, sync, OS integration gaps |
| Mobile | Suite responsive web/PWA | Capacitor 8 + selected AFFiNE native wrapper patterns | Same Suite UI bundled in Android/iOS | Native plugins, offline sync and missing touch UX |
| AI Studio | Frappe auth, permissions, audit and jobs | GenOffice AI provider/agent/CLI/MCP/document operations | One Frappe-controlled AI gateway | Only provider connectors/policies missing |

## Do not do these things

- Do not create a second top-level Suite shell.
- Do not copy all of AFFiNE or GenOffice.
- Do not use Umo as a replacement for full DOCX editing.
- Do not treat Univer workbook JSON as XLSX.
- Do not install Univer 1.4.0 alongside Casual Sheets' pinned 0.25 fork.
- Do not assume Casual Slides' Univer 0.24 runtime is interchangeable with Sheets 0.25.
- Do not connect Hocuspocus v2 and v4 clients without protocol tests.
- Do not store Office binaries/primary content in a new generic JSON DocType.
- Do not implement PDF signing cryptography yourself.
