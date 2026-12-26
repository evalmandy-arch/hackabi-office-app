# Frontend production audit triage

Source: `yarn audit --groups dependencies` in the frontend workspace
(2026-12-18): **2 critical, 61 high, 37 moderate, 18 low** advisories.
This document separates what ships in the browser bundle from build-only
tooling and records the exceptions.

## Shipped (in the browser production graph)

| Package | Version | Sev | Path | Why it ships | Action |
| --- | --- | --- | --- | --- | --- |
| websocket-driver | 0.7.5 | critical | firebase → @firebase/database → faye-websocket | Firebase realtime database client | Upgrade firebase (GHSA-v36f-rjg3-3v46); until then the DoS/corruption needs a malicious server, which we do not talk to |
| undici | 7.28.0 | high | cheerio | HTML parsing helper in the bundle | Upgrade cheerio/undici (several GHSAs incl. TLS bypass, cache poisoning) |
| @vue/server-renderer | 3.5.39 | high | vue | vue's SSR half | Upgrade vue ≥3.5.42 (GHSA-g2v6-rqmx-r4w6 - XSS in SSR only; the SPA does not SSR) |
| socket.io-parser | 4.2.6 | high | socket.io-client | realtime client | Upgrade socket.io-client ≥4.2.7 (GHSA-2m8v-j782-fhvr) |
| ws | 8.21.0 | high | socket.io-client → engine.io-client | realtime client | Upgrade ws ≥8.22.3 (GHSA-37g9-w4hg-h9qr) |
| dompurify | 3.4.11 | high | direct + frappe-ui | sanitises HTML at runtime | Upgrade dompurify ≥3.5.0 (GHSA-hrxw-jjj6-2g2j) |

## Build-only (never in the browser bundle)

| Package | Path | Reason |
| --- | --- | --- |
| postcss 8.5.28 | frappe-ui → @vue/compiler-sfc, tailwindcss | compiles CSS at build time |
| fast-uri | not in the production graph | tooling only |
| brace-expansion | not in the production graph | tooling only |

## Exceptions

- **postcss**: owned by `frappe-ui` (a dependency, not devDependency) and used
  only by the build. Moving it would mean forking `frappe-ui`; the advisory
  (GHSA-r28c-9q8g-f849, source-map path traversal) needs attacker-controlled CSS
  input at build time. Recorded, not fixed.
- **websocket-driver**: no fixed release for the major firebase uses yet; the
  attack requires a hostile WebSocket server.

## Tooling to move to devDependencies

None of the remaining findings is a package we declare in `dependencies`; they
are transitive production deps of `frappe-ui`, `vue`, `firebase` and
`socket.io-client`. `postcss`/`tailwindcss` are already devDependencies in our
own `package.json`; the duplicate copies come from `frappe-ui`'s own deps.

## Follow-up

Upgrade in one PR: `vue`, `firebase`, `socket.io-client`, `dompurify`,
`cheerio`, then re-run the audit and expect the high count to drop sharply.
