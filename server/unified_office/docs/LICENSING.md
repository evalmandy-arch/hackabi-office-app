# Licensing and provenance notes — 2026-11-14

This is an engineering inventory, not legal advice. Verify all nested licenses, NOTICE files, fonts, icons, dependencies and generated assets at the exact pinned commit before distribution.

| Source | Observed license | Reuse rule |
|---|---|---|
| Frappe Suite | AGPL-3.0 | Base application; review AGPL obligations for distributed and hosted offerings |
| Frappe UI | MIT | Use exact Suite submodule commit |
| Umo Editor | MIT | Preserve copyright/license; editor does not guarantee DOCX fidelity |
| Univer OSS | Apache-2.0 | Use OSS-only packages; Casual Office uses separate pinned forks/versions |
| Casual Docs outer repo | Apache-2.0 | Outer project code follows its LICENSE |
| Casual Docs `docx-editor/` | MIT (EigenPal) | Preserve nested MIT license and EigenPal attribution when extracting those files |
| Casual Sheets | Apache-2.0 | Preserve notices and fork/submodule attribution |
| Casual Slides | Apache-2.0 | Preserve notices and custom Univer fork provenance |
| OpenDoc/OpenCalc/OpenPresent/OpenSeal | Apache-2.0 | Preserve notices; maturity is pre-release/alpha/pre-alpha as recorded |
| GenOffice | Apache-2.0 public root | Do not copy `ee/` or its assets unless separately licensed; preserve third-party notices and Unicode/font licenses |
| Casual Desktop | Apache-2.0 | Preserve notices; reuse Tauri shell code, not branding assets without permission |
| BlockSuite standalone | MPL-2.0 | Keep MPL file notices; disclose modifications to covered files as required |
| AFFiNE | Mixed/path-specific | Root LICENSE describes MIT outside `packages/backend` and `packages/common/native`; `packages/backend/server/LICENSE` is EE license. Do not copy excluded paths |
| CasualOffice collaboration/design submodules | Verify exact repo license and NOTICE | Keep pinned commit and parent gitlink provenance; no assumption based on parent LICENSE |

## Product-level considerations

- Frappe Suite's AGPL-3.0 is the base platform licensing constraint. Consult counsel about modifications, linked components, hosted service and commercial distribution.
- Apache-2.0 and MIT components generally allow embedding subject to notices/conditions, but they do not remove obligations from the AGPL platform.
- MPL-2.0 applies at file level in relevant cases; changes to covered files have source-disclosure obligations when distributed.
- Preserve copyright headers. Do not strip logos, attribution, NOTICE files, license texts or font notices.
- Do not reuse proprietary WPS assets, code, branding or templates; WPS is a feature benchmark, not a source repository.
