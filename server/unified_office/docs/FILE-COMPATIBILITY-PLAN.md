# Office file compatibility lab

The format engine and the visible editor are separate responsibilities. Select one authoritative writer/serializer per format. Other tools can run as independent validators or renderers.

## Initial candidates

| Format | Editing UI | Format engine candidates | Decision |
|---|---|---|---|
| DOCX | Casual Docs React editor | Casual Docs core; GenOffice DOCX engine; OpenDoc Rust/WASM | Casual Docs UI initially; compare all three on a real Office corpus before choosing canonical writer |
| XLSX/XLSM/ODS | Casual Sheets full app (`Univer 0.25` fork) | Casual Sheets ExcelJS/SDK pipeline; GenOffice xlsx-gateway; OpenCalc Rust/WASM | Keep Casual Sheets UI; compare OpenCalc/GenOffice importer/exporter; never silently discard unknown parts |
| PPTX | Casual Slides app (`Univer 0.24` fork) | Casual Slides PPTX pipeline; GenOffice PPTX engine/ops; OpenPresent Rust/WASM | Keep Casual Slides UI; use OpenPresent as future preservation engine after parity |
| PDF | GenOffice PDF processing + selected PDF viewer/renderer | OpenSeal PDF/signing crates; vetted PDF libs | Keep editing and signing separate; signing service owns cryptographic operations |

## Corpus requirements

Store licensed/public fixtures and internally authored fixtures for: complex paragraphs/styles, headers/footers/sections, columns, tables, comments, track changes, fields, footnotes/endnotes, equations, charts, embedded workbooks, drawings, textboxes, RTL, fonts, macros, external links, custom XML, themes, animations, SmartArt, media, digital signatures, forms, attachments and encrypted documents.

For every fixture:
1. import/open with source tool;
2. render before and after with a pinned renderer (Microsoft Office where available; LibreOffice for comparison, not as truth);
3. perform representative edit;
4. save and reopen;
5. compare visible output, structured model, ZIP parts and relationships;
6. report all unsupported features and preserved passthrough parts;
7. ensure unsupported data is never silently removed.

## Quality policy

- No format compatibility percentage without a reproducible fixture set and tracker.
- Use byte-preserving/surgical edits when an engine supports them.
- Macros do not execute in browser or server preview.
- Macro-bearing documents show an explicit support warning; preserve macro parts where safe and licensed.
- Do not use user-provided HTML or PDF as trusted content; sanitize/sandbox.
- Every save creates a new revision or performs a conflict-safe compare-and-swap.
