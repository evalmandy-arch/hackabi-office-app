# SignuDoc mail: SMTP through the Suite relay

The pinned Sign service (`/sign`, `NYLLON-SOFTWARE/SignuDoc` @
`4d16b882ae87a227fccb062a03244a4399473606`) normally sends through Resend. A
host patch adds `EMAIL_DRIVER=smtp` so it sends through the Suite's own
Frappe Mail / Stalwart SMTP relay instead. Nothing changes for `capture` or
`resend`: those keep using their original code and environment variables.

## Exact environment keys

Compose passes these into the container; set them in `scripts/bench/.env.apps`
on the server (never in git).

| Key | Value for the Suite relay | Notes |
|---|---|---|
| `EMAIL_DRIVER` | `smtp` | Driver selector. `SIGN_EMAIL_DRIVER=smtp` is accepted as the legacy host-side name. Unset/`capture`/`resend` behave exactly as before. |
| `SMTP_HOST` | `mail.hackabi.com` | Required when `EMAIL_DRIVER=smtp`. |
| `SMTP_PORT` | `587` | Required; must be an integer 1–65535. |
| `SMTP_USERNAME` | mailbox user, e.g. `notifications@hackabi.com` | Required. Also the fallback From address when no sender was configured. |
| `SMTP_PASSWORD` | relay mailbox secret | Required. Keep it only in `.env.apps` on the server. |
| `SMTP_FROM_ADDRESS` | sender address | Optional. Takes precedence over `EMAIL_FROM_ADDRESS` and the sender saved in SignuDoc settings. |
| `EMAIL_FROM_ADDRESS` | sender address | Optional alias for `SMTP_FROM_ADDRESS`. Set at most one. |
| `SMTP_TLS` | `starttls` (default) | `starttls` requires the relay to upgrade via STARTTLS; `ssl`/`smtps` uses implicit TLS; `none` sends without TLS (trusted networks only). Unknown values fail configuration. |
| `RESEND_API_KEY` | — | Ignored in SMTP mode; still used in `resend` mode. |

`SMTP_FROM_ADDRESS` / `EMAIL_FROM_ADDRESS` are read **only** in SMTP mode, so
a Resend install is unaffected even if those variables happen to be present.

## How sending works

`createEmailService()` in `src/lib/services/email.ts` still owns the service
interface. When the driver is `smtp`, it returns the new nodemailer-backed
service in `src/lib/services/smtp-email.ts`:

- From is resolved with SignuDoc's existing address resolver; the env sender
  wins, then the address saved in Settings, then `SMTP_USERNAME`.
- Reply-To is the message's explicit reply-to or the install's support address.
- Attachments are passed through; batches with attachments are rejected, as in
  the Resend driver.
- Missing or invalid SMTP configuration fails at send time with an
  `email service requires environment variables: …` error, the same error
  shape Resend uses. This keeps flows that send mail as a side effect from
  failing for users who are not sending.
- Settings → Organization shows the sender as ready in SMTP mode (there is no
  Resend domain to verify), and no Resend API call is made.

`nodemailer` 10.6.3 is pinned in the patched `package.json` / `package-lock.json`.
It has no transitive dependencies.

## Build and deploy (operator steps)

Buildscript and compose copies live in `scripts/bench/` in this repo and on the
server in `/home/ubuntu/office-apps/`:

```bash
cd /home/ubuntu/office-apps
# .env.apps already exists with the live secrets; add/set the SMTP keys there.
# build-app-images.sh fetches the pin, applies basePath + SMTP patches, builds.
sudo -n bash build-app-images.sh
sudo -n docker compose -f office-apps-compose.yml --env-file .env.apps up -d
# optional smoke check:
sudo -n docker exec office-signudoc-1 node -e 'console.log(process.env.EMAIL_DRIVER, process.env.SMTP_HOST)'
```

Do not put real credentials in this repository or in the image. The Python
patch and the build script contain placeholders only.

## Rollback

Set `EMAIL_DRIVER=capture` (or `resend`) in `.env.apps`, recreate the container,
and no SMTP code path is used. To drop the driver from future builds, remove
the `git apply` block from the build script; the patch file alone changes
nothing.
