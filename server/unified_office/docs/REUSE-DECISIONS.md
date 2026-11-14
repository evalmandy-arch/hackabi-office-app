# Reuse decisions and build-gap policy

## Approved initial candidates
- Frappe UI: primary shell and shared Vue components.
- Umo: embedded rich-content editor for pages/notes and a Writer integration candidate.
- Univer: embedded Sheets SDK candidate; use OSS plugins only unless a commercial license is approved.
- BlockSuite: optional canvas/knowledge editor candidate.
- Tauri 2: desktop shell for the same web frontend.
- Capacitor 8: mobile shell for the same web frontend.
- GenOffice: local processing, AI operations, CLI/MCP and PDFium-based capabilities, subject to license/path audit.
- Casual Office: specialist DOCX/XLSX/PPTX and signature engine candidates; test exact repo maturity.
- OpenSeal + pyHanko: signing engine and independent verification candidates, not production-approved yet.

## Reject these shortcuts
- Do not replace Frappe Drive with a second file database.
- Do not transplant the full AFFiNE app just to use BlockSuite.
- Do not equate Umo JSON/HTML with full DOCX package preservation.
- Do not equate Univer snapshot JSON with XLSX.
- Do not fork or embed the whole GenOffice Electron app inside Frappe.
- Do not write new PDF cryptography.
- Do not start a second collaboration system before comparing current Suite Yjs/Hocuspocus architecture with the editor's requirements.

## Gap approval template
For every proposed new feature, record:
- User-facing requirement and acceptance criteria.
- Existing Frappe implementation search result.
- Upstream repositories/files/tests examined.
- Why existing code cannot be reused or adapted.
- Security/license implications.
- Smallest implementation that closes the gap.
- Regression and compatibility tests.
