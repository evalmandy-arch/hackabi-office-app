# SignuDoc host patches

Upstream: `NYLLON-SOFTWARE/SignuDoc` (MIT), pinned at
`4d16b882ae87a227fccb062a03244a4399473606` in
`server/unified_office/upstreams/upstreams.lock.json`. The upstream tree is
never modified in place; the build fetches the exact pin and applies these
small patches at build time.

## `0001-smtp-email-driver.patch`

Adds a third `EMAIL_DRIVER`, `smtp`, that sends through the Suite's own
Frappe Mail / Stalwart relay. The existing `capture` and `resend` drivers keep
their code paths unchanged: the driver switch only takes the SMTP branch when
`EMAIL_DRIVER` is literally `smtp` (case-insensitive, trimmed).

What the patch changes in the pinned source:

| File | Change |
|---|---|
| `src/lib/services/smtp-email.ts` (new) | Small nodemailer transport. STARTTLS by default (`requireTLS`), optional `ssl`/`smtps`/`none`, attachment and batch behaviour matching the existing drivers. |
| `src/lib/services/smtp-email.test.ts` (new) | Tests driver selection, missing-config rejection, the outgoing message (From / reply-to / idempotency header) and attachment limits. Uses a fake transport; no network. |
| `src/lib/services/email.ts` | Accepts `smtp` in `EmailDriver` / `resolveEmailDriver`, routes `createEmailService` to the new transport, and uses `SMTP_USERNAME` as the last-resort From address. |
| `src/lib/utils/env.ts` | `SMTP_FROM_ADDRESS` / `EMAIL_FROM_ADDRESS` are read **only** when `EMAIL_DRIVER=smtp`; other drivers still use `RESEND_FROM_EMAIL` exactly as before. |
| `src/lib/email-status.ts` | An SMTP install reports the configured sender as ready instead of asking for a Resend API key. No Resend API call is made. |
| `package.json`, `package-lock.json` | Adds `nodemailer` 10.6.3 (pinned, no transitive dependencies). |
| `.env.example` | Documents the SMTP keys. |

No credentials appear in the patch. The image never contains SMTP secrets:
compose injects them at runtime.

### How this patch was made

1. Clone the exact pin with `git init`, `git fetch --depth 1 origin <pin>`,
   `git checkout FETCH_HEAD`; verify `git rev-parse HEAD` equals the pin.
2. Apply the source edits above.
3. `git add -A && git diff --cached --binary > 0001-smtp-email-driver.patch`.

### How it is applied

`scripts/bench/build-app-images.sh` runs after fetching the pin and after the
`/sign` `basePath` edit. It checks with `git apply --check` first, then
`git apply`. It looks for the patch next to the script (the server copy) or at
`server/unified_office/patches/signudoc/` in this repo; `SIGNUDOC_PATCH` can
override the path. The image name stays `hackabi-signudoc:latest` and compose
keeps `APP_BASE_PATH=/sign`.

### Verify without deploying

```bash
# Against a clean checkout of the pin:
git -C <pinned-tree> apply --check 0001-smtp-email-driver.patch
git -C <pinned-tree> apply 0001-smtp-email-driver.patch
python3 -m json.tool <pinned-tree>/package.json >/dev/null
python3 -m json.tool <pinned-tree>/package-lock.json >/dev/null

# After an image build (not done here):
npm test                     # includes src/lib/services/smtp-email.test.ts
npm run typecheck
```

### Rollback

Set `EMAIL_DRIVER=capture` (or `resend`) and recreate the container with the
old image; no SignuDoc code needs to be removed. To remove the driver from
future builds, delete the `git apply` block from the build script. The patch
file itself is inert unless the build script applies it.
