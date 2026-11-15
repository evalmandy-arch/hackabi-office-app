# DOCX corpus — what "supports DOCX" has to survive

The Writer milestone is not "the editor opens". It is: a set of documents that
use the awkward parts of the format open, edit, save and reopen without losing
anything a user would notice. This file defines that set, and the command that
proves it.

## The harness

`scripts/docx-part-diff.py` unzips both files and compares them part by part.
A round trip always rewrites timestamps and re-zips, so byte equality is the
wrong test; the real failure is **a part that disappears or loses content**.

```bash
python3 scripts/docx-part-diff.py fixtures/report.docx /tmp/report.saved.docx
```

Exit `0` means every original part is still present and every change is
bookkeeping (rsids, `docProps/core.xml` timestamps). Exit `1` means a part was
lost — that is a data-loss bug, not a cosmetic one. `--json` is for CI.

The sanctioned round trip is:

1. open the fixture in `/writer/docx/<id>`
2. change one word in the first paragraph
3. Save
4. download the stored file, run the harness against the original

## The corpus

Twenty-five documents, each chosen for a part of the format that naive editors
break. They live outside git (real customer-shaped files, some licensed), with
a manifest of expected outcomes in `fixtures/docx/corpus.json`.

| # | Class | Exercises | Failure it catches |
|---|---|---|---|
| 1 | Plain text | `document.xml`, styles | baseline |
| 2 | Headings 1–9 + TOC field | style inheritance, `w:fldSimple` | TOC dropped/reflowed to static text |
| 3 | Nested lists, 4 levels, restart | `numbering.xml` | numbering collapsing to bullets |
| 4 | Tables: merged cells, header repeat | `w:tbl`, `w:tblHeader` | merges flattened |
| 5 | Tables inside tables | nested `w:tbl` | inner table lost |
| 6 | Inline images (PNG, JPEG) | `media/`, `wp:inline` | image re-encoded or dropped |
| 7 | Floating image, tight/behind wrap | `wp:anchor` | wrap reverts to inline |
| 8 | Image with crop + alt text | `a:srcRect`, `wp:docPr` | crop lost |
| 9 | Headers/footers, first/odd/even | `header*.xml`, `w:titlePg` | first-page header dropped |
| 10 | Page numbers, total pages field | field results | fields frozen at old numbers |
| 11 | Section breaks, landscape mid-document | `w:sectPr` per section | whole doc becomes landscape |
| 12 | Multi-column section | `w:cols` | columns lost |
| 13 | Footnotes + endnotes | `footnotes.xml` | notes deleted |
| 14 | Comments, resolved and open | `comments.xml` | comments stripped on save |
| 15 | Tracked changes, mixed authors | `w:ins` / `w:del` | revisions silently accepted |
| 16 | Highlight, shading, borders | run/paragraph properties | formatting flattened |
| 17 | Custom styles (company template) | `styles.xml` | styles renamed/dropped |
| 18 | Text boxes + shapes | `w:txbxContent`, `mc:AlternateContent` | shapes lost |
| 19 | SmartArt / chart | `diagrams/`, `charts/` | drawing replaced by image |
| 20 | Hyperlinks, internal bookmarks | `w:hyperlink` | links become text |
| 21 | RTL + complex script | `w:rtl`, `w:cs` | direction reversed |
| 22 | Embedded font | `fontTable.xml`, `fonts/` | font substituted |
| 23 | Macro-enabled `.docm` | `vbaProject.bin` | macro part dropped (must refuse, not strip) |
| 24 | 120-page document | performance, paging | timeout / memory blow-up |
| 25 | Document with `w:altChunk` / unknown parts | extension survival | unknown part discarded |

### Expected outcome per class

- **1–22:** a clean round trip. Changed parts allowed only for the edit made.
- **23:** the editor may refuse `.docm`. It must not silently save a `.docx`
  with the macro part removed.
- **25:** unknown parts are preserved byte-for-byte or the save is refused with
  a message naming the part.

## Current status

| Check | Status |
|---|---|
| Harness written | yes |
| Bundle built from pin | yes (17 MB, 38 files, deployed) |
| Storage path proven on 3 real DOCX files | yes — 21/21, see `docs/FIRST-SLICE.md` |
| Class 1 round trip through the **editor** | **yes** — text added in the editor, one `w:t` grown by one run; `docx-part-diff`: 8 identical parts, 4 volatile/bookkeeping, 1 changed content part; no loss |
| Class 1 in a second browser | pending in-browser conflict test |
| Classes 2–25 | not run |
| `.docm` refusal | not implemented |

The distinction matters: the *storage* half is proven (bytes in, bytes out, no
silent overwrite, no unauthorised write). The *serialisation* half — does the
engine keep headers, TOC fields, tracked changes — is unmeasured. Until the
table above is green, the honest statement is: *the engine opens DOCX; its
fidelity is unmeasured.* The feature compilation marks exactly this with
**VERIFY**.
