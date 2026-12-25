# Dependency exceptions

Advisories we know about and accept for now, each with its use, mitigation and a
review date. Owning gate: the unit-test audit step (`pip-audit --no-deps
--disable-pip` on `requirements.lock.txt`) and `docs/FRONTEND_AUDIT.md`.

| Package | Version | Advisory | Use | Mitigation | Review |
| --- | --- | --- | --- | --- | --- |
| pdfkit | 1.0.0 | PYSEC-2026-2860 (command execution via `from_string`) | Server-side PDF rendering for print formats | Only render templates we control; never pass user HTML to `from_string`/`from_url`; the wkhtmltopdf process inherits no tenant credentials; inbound HTML is sanitised by `bleach` first. No fixed release exists. | 2027-03-31 |
| orjson | 3.11.9 | PYSEC-2026-4403 / 4405 / 4406 | JSON serialisation everywhere | Advisories need crafted, in-process input (memoryview, hash collisions, nested-array dump). Inputs come from Frappe's own request parsing, not from a native extension we expose. No fix published. | 2027-03-31 |
| bleach | 6.3.0 | GHSA-g75f-g53v-794x (no fix) | HTML sanitising | The unfixed advisory is the email-linkification path; sanitised output is not re-parsed as HTML in our templates. | 2027-03-31 |
| websocket-driver | 0.7.5 | GHSA-v36f-rjg3-3v46 (critical) | Real-time client (firebase) in the SPA | Requires a hostile WebSocket server; the app connects only to configured same-origin/tenant endpoints. Resolution to 0.8.3 is prepared for the lockfile-refresh job. | 2027-03-31 |
| postcss | 8.5.28 | GHSA-r28c-9q8g-f849 | Build-time CSS only | Not in the browser bundle; attacker-controlled CSS at build time is not a runtime path. Owned by `frappe-ui`. | 2027-03-31 |

Fixed or tracked elsewhere: `oauthlib` 4.0.0 -> **4.0.1** (CVE-2026-49272);
`soupsieve` 4.0.0 (CVE-2026-126190) and `opentelemetry-api` 1.45.2
(CVE-2026-126360) are upgrade targets; `bleach` 6.4.0 fixes two of its three.
