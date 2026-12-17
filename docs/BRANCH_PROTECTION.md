# Branch protection for main (proposal)

Not applied: the rules are the owner's to enable in GitHub. They follow the
gates as they exist today.

## Required status checks

| Check | Workflow / job | Why |
| --- | --- | --- |
| `tenant-verify` | container.yml | T0.3 tenant config, HTTP checks, branding |
| `booking-verify` | container.yml | Track B calendar/webhook checks |
| `collab-verify` | container.yml | T0.4 grants, relay code, grant endpoint |
| `opencalendar-verify` | container.yml | Booking replacement evaluation |
| `release-verify` | container.yml | Reproducible release, image, site smoke |
| frontend | spa.yml | SPA build, host lint, Playwright |
| mobile / android | mobile.yml, android.yml | APK and phone layout |
| engines / editors | engines.yml, editors.yml | editor bundles |

Jobs that are skipped for a given dispatch (for example `booking-verify` on a
tenant dispatch) should be marked "skipped counts as success" only while the
workflow is dispatched per target; once all gates run on every PR, require
them all.

## Rules

- Require a pull request before merging; no direct pushes, including admins
  (the owner can keep an admin bypass, but it should be deliberate).
- Require the checks above to pass, with "Require branches to be up to date
  before merging" on.
- Require at least one approval for changes outside `docs/` (self-approval is
  allowed for a solo owner only by admin bypass).
- Dismiss stale approvals on new commits.
- Restrict force pushes and deletions on `main`.
- Require signed commits only if the owner signs; otherwise require linear
  history (squash) so a release tag always names a commit that was reviewed.
- Tag protection: only `v*` tags, created from `main` after these checks
  (T0.7 owns the release tag gate).

## Before enabling

`main` still has workflows that run on push, and PR #1 is open: enabling
"require PR" now would block the owner's own direct pushes. The migration is:
merge PR #1, enable the rules, then work through PRs.
