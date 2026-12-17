# Flow (Assistant) in the suite

Findings from the stock Frappe source at the pinned SHA (`d5559331`, v16.64.0),
read-only; no Flow method was called. Flow lives at `frappe/flow` and is served
at `/flow`.

## Whitelisted methods (46)

`frappe/flow/api/api.py`: boot, is_enabled, create_session, session,
list_sessions, skills, run, resume, screen_result, save_secret, abort,
cancel_pending, rewind, compact, entries, system_prompt, set_model, set_title,
set_approval_mode, set_prefs, delete_session, list_shares, share_session,
unshare_session, set_general_access, find_users, sync_session,
submit_feedback, attach_file, cleanup_attachments.
`frappe/flow/api/guest.py`: start, send, entries, can_stream (all guest).
`frappe/flow/api/setup.py`: setup_options, connect, use_site_key, services,
add_model, remove_provider.
`frappe/flow/daemon/callback.py`: callback (guest, authenticated).
`flow_knowledge_source`: resync, reconcile; `flow_model`: test_connection,
get_provider_models; `flow_tool`: unavailable_tools.

## What a drawer connection could show

Assistant availability (`is_enabled`), the user's sessions and entries,
skills and models, running/resuming a prompt, shares of a session, attaching
files, and - only if the UI exposed them - provider setup (`setup_options`,
`connect`, `use_site_key`). The drawer in this suite calls **only**
`is_enabled`; the setup methods are never reachable (`apps/flow/availability.ts`).

## Guest methods: defaults and requirements

- They work only with an agent whose `Flow Agent.public` is set; `start`
  creates a chat owned by **Guest**, runs tools **as Guest in Auto-approve**
  (no one is there to approve), and returns a one-time token.
- `send`/`entries` need that token (stored hashed on the session); `can_stream`
  is asked by the realtime relay with the token's SHA-256.
- Rate limit: 30 messages/hour by default (`Flow Settings.guest_messages_per_hour`).
  Note: the field defaults to 0 and the code falls back to 30 when it is 0, so
  setting it to 0 does **not** disable guest chat.
- Provisioning default added: `ho_tenant`'s `after_install` makes every Flow
  agent non-public (`disable_flow_guest_access`), so guest chat is off unless a
  tenant deliberately marks an agent public.

## Daemon callback

`callback` is guest-whitelisted but authenticates first (shared secret between
site and flow server). It then executes tools **as the session owner**
(`frappe.set_user(session.owner)`), after checking the owner is enabled and the
sub-agent belongs to the session's agent. Timeouts: 600 s to start, 1500 s per
tool. It is not a public endpoint: the HMAC check is the gate.

## Session sharing and general access

- `share_session(session, user)` gives another **Flow user** live read-only
  access (Frappe docshare + notification).
- `set_general_access(session, access)` is `Restricted` (only people added) or
  `Everyone` (every Flow user can view). Neither grants write access.
- Writes stay with the session owner.

## One bench, many sites

The daemon is **one flow server per bench**: bench-wide state in
`sites/flow-server/`, a unix socket, one `flow_server` file lock. Each site has
its own secret in `site_config.json`, its sessions under `private/flow/`, and
its own extensions directory. Clients speak to the socket "as one site"
(`DaemonClient` carries the site and its token), so one daemon serves every
site on the bench without sharing their data.
