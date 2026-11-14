# Third-party license and maturity checks

This is a preliminary review register, not legal advice. Recheck exact checked-out commits and all transitive dependencies before redistribution.

| Project | Preliminary license/condition | Handling |
|---|---|---|
| Frappe / Frappe Suite | AGPL family | Keep license and evaluate combined distribution/SaaS obligations |
| Frappe UI | MIT | Preserve copyright/license |
| Umo Editor | MIT | Preserve copyright and required interface attribution/link notices |
| Univer OSS packages | Apache-2.0 | Keep NOTICE/license; do not assume commercial plugins/server SDK are OSS |
| BlockSuite | MPL-2.0 | Preserve notices; review modified-file source obligations |
| AFFiNE | Mixed/path-specific: root MIT with backend/native path exceptions | Prefer BlockSuite only; inspect per-path license before copying |
| Casual Office repos | Commonly Apache-2.0, but check every repo and vendored dependency | Preserve notices and confirm repository-specific maturity |
| GenOffice | Public app code Apache-2.0; `ee/` has separate enterprise licensing | Exclude `ee/` unless separately licensed |
| OpenSeal | Apache-2.0 candidate; pre-alpha maturity | Security review before production signing |
| pyHanko | AGPL/commercial dual licensing conditions | Choose a compliant deployment/commercial license before embedding/distributing |
| Tauri | MIT/Apache-2.0 ecosystem | Preserve notices |
| Capacitor | MIT | Preserve notices |

## Release gates
- Generate an SBOM (CycloneDX or SPDX).
- Keep a copy of every upstream LICENSE/NOTICE file.
- Run license scanning on source and transitive npm/Cargo/Python dependencies.
- Track source repo, commit SHA, copied paths and local patches.
- Have counsel review AGPL + proprietary services, SaaS, and distribution model.
- Never assume a separate service automatically removes license obligations.
