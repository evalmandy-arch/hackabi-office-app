# Baked Home Office customizations

These are the customizations that previously lived only on the VPS as runtime
hotfixes (`/root/ho_ensure_customizations.sh` and patched local images). They
are applied at release image build time by `apply_customizations.sh`:

- **Raven Teams merge** (`raven/`): Gameplan-compatible data model and
  `raven.api.teams.*` API, native task cards / Create Task dialog / consolidated
  Profile page, and Raven stream/type patches (`patch_raven_ui.py`,
  `patch_raven_ui2.py`). Custom Fields are created idempotently by `office-init`
  via `raven.teams_merge_fields.run`.
- **Gameplan** (`patch_gameplan_profile.py`): `/g/more` redirects to the single
  Raven Profile page and Gameplan/Raven share theme storage (`g.html` fallback,
  source and built router/index assets).
- **Frappe OAuth2** (`patch_frappe_oauth.py`): `authorize()` builds HTTPS
  redirects when the TLS-terminating proxy sends `X-Forwarded-Proto: https`.

Engine chrome-parity overlays (Writer/Slides/Sheets enterprise Share dialog,
ribbon parity, Slides host-owned mode) live under
`server/unified_office/patches/{opendoc/0038-suite-parity,pptx,xlsx}` and are
installed by `server/unified_office/scripts/apply-parity.py` from the three
`build-*.sh` scripts.
