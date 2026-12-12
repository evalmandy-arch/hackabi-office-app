# Booking service inventory (T0.3)

Read-only inventory, per rule 13. Nothing here changes the live site, its
database or its routing. **Production data counts are pending the repo details
you are about to send** — no live query was run, and none is implied.

## What is behind `/tymeslot`

- The launcher calls it **Booking**; the upstream product is **Tymeslot**.
- Tymeslot has no subpath support, so deployment serves it on its own hostname
  (`book.hackabi.com`, parameterized as `HO_BOOKING_HOST` in
  `scripts/bench/tymeslot-compose.yml:2,49`). An unused nginx proxy under
  `/tymeslot` exists at `scripts/bench/tymeslot-proxy.conf:9-36`.
- Traefik route `Host(\`${HO_BOOKING_HOST}\`)`, priority 30, service port 4000
  (`tymeslot-compose.yml:46-54`).

## Repo, version, licence

| Field | Value | Evidence |
| --- | --- | --- |
| Image | `luka1thb/tymeslot@sha256:2dd724cff2514ddec6db57962eef3243d10ce0624d3c8cb550fed51857c7a86f` | `tymeslot-compose.yml:10` (immutable digest) |
| Upstream repo | `luka1thb/tymeslot` — **unconfirmed**: the GitHub API returns 404 for that path, so the source repository must be confirmed from the repo details you will provide. | `tymeslot-compose.yml:10`, GitHub API lookup |
| Version | Pinned by image digest; no semantic version is declared in this repository. | `tymeslot-compose.yml:10` |
| Licence | **Unknown from this repository**; must be confirmed from the upstream repository's licence file. | no licence file vendored here |

## Data store

- PostgreSQL inside the same container, volume `tymeslot_pg` mounted at
  `/var/lib/postgresql/data`; application files on `tymeslot_data` at
  `/app/data` (`tymeslot-compose.yml:41-43,60-62`).
- Repository evidence of the schema (from `provision_tymeslot_caldav.py`):
  `users`, `profiles`, `calendar_integrations`, `weekly_availability`,
  `theme_customizations`, `video_integrations`, `meeting_types`,
  `onboarding_completed_at` on `users`.
- Secrets: `SECRET_KEY_BASE`, `DATA_ENCRYPTION_KEY`, SMTP password, CalDAV
  credentials, all from the host env file `.env.tymeslot`
  (`scripts/bench/.env.tymeslot.example`), never from the image.

## Authentication and OAuth client

- SSO only: `ENABLE_OAUTH_AUTH=true`, `PASSWORD_AUTH_ENABLED=false`,
  `REGISTRATION_ENABLED=true` so Frappe SSO can provision accounts
  (`tymeslot-compose.yml:26-40`).
- Generic OIDC against Frappe: `OAUTH_*` env values and callback
  `https://${HO_BOOKING_HOST}/auth/oauth/callback` (`tymeslot-compose.yml:30-38`).
- The Frappe-side OAuth Client is `ies297pml2` with redirect URI
  `https://book.hackabi.com/auth/oauth/callback` (recorded in T0.0 discovery).
  Its client secret is held in site config / env, not in this repository.
- Mailbox passwords are encrypted with `/app/data/tymeslot_encrypt_credentials.exs`
  and written only as ciphertext into `calendar_integrations`
  (`provision_tymeslot_caldav.py:49-65,182-190`).

## API surface the suite uses

- Launcher entry: `appUrls.booking` (site config `suite_booking_url`, old key
  `suite_tymeslot_url` read-only) starts at `/auth/oauth`, which triggers SSO
  and avoids a second login page.
- CalDAV provisioning writes `calendar_integrations` directly via `psql` and
  `/app/bin/tymeslot rpc`, and configures `meeting_types` with
  `video_integrations` using Suite Meet (`linkroom`, `https://desk.hackabi.com/meet`)
  (`provision_tymeslot_caldav.py:138-151,183-190`).
- Suite Meet is the default video provider; Tymeslot has no other suite-side
  API integration in this repository.
- Outbound mail uses the Frappe Mail/Stalwart SMTP relay; two-way calendar
  sync uses the Frappe Mail CalDAV endpoint `${HO_MAIL_HOST}/dav/cal/`
  (`tymeslot-compose.yml:3-4,17-25`).

## Production data (counts only)

**Pending** the repo details you are about to send. No live query was run.
The fields to fill are: number of Booking users, meeting types, events/bookings,
calendar integrations, video integrations, and enabled OAuth clients — counts
only, no identifiers or personal data.
