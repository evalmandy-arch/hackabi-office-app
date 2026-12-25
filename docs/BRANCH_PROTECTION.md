# Branch protection for main (proposal)

Not applied: the rules are the owner's to enable in GitHub. They follow the
gates as they exist today.

## Required status checks (aggregator model)

Only the three aggregators are required. Each gate job is always-running and
fails when a needed job failed or was cancelled; a skipped job counts as ok.

| Required check | Workflow / job |
| --- | --- |
| `Build container image / container-gate` | container.yml |
| `Build SPA / spa-gate` | spa.yml |
| `Build mobile APK / mobile-gate` | mobile.yml |

Individual jobs (`tenant-verify`, `collab-verify`, `release-verify`, `spa`,
`apk`, ...) stay visible but are not required: adding a gate then means adding
it to the aggregator's `needs`, not to the branch protection rules.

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



## Exact check names (GitHub shows `<workflow> / <job>`)

- `Build container image / tenant-verify`
- `Build container image / booking-verify`
- `Build container image / collab-verify`
- `Build container image / opencalendar-verify`
- `Build container image / release-verify`
- `Build SPA / frontend` (spa.yml)
- `Build mobile APK / build` (mobile.yml)
- `Build Android APK / build` (android.yml)
- `Build office engines / <engine>` and `Build editors / <job>` (engines.yml, editors.yml)

The names are the job keys, so renaming a job silently un-requires it: after a
workflow rename, update the protection rule in the same PR.

## Trigger model after this change

- `container.yml`: `tenant-verify` and `collab-verify` on every pull request to
  `server/**`; `release-verify` nightly, on the `release-verify` label, or by
  dispatch; `booking-verify`/`opencalendar-verify` by dispatch.
- `spa.yml`, `mobile.yml`: pull requests with path filters (already).
- `engines.yml`, `editors.yml`, `android.yml`: main pushes today; move to PRs
  before they are required.

## New-gate migration order

1. Merge PR #1 to `main` (it carries the publish-trigger fix and no `:latest`).
2. Merge T0.2, then T0.3, then T0.4 - each retargeted to `main`, each with CI on
   `main` after the merge.
3. Enable protection with the gates that are green today (frontend, tenant).
4. Add `collab-verify` once the T0.4 branch is merged and green on `main`.
5. Add `release-verify` as required only after the nightly has been green for a
   week (it is long-running: keep it out of the PR critical path).
6. Add `booking-verify`, `opencalendar-verify`, mobile and engine gates as each
   becomes a PR trigger.

## Before enabling

`main` still has workflows that run on push, and PR #1 is open: enabling
"require PR" now would block the owner's own direct pushes. The migration is:
merge PR #1, enable the rules, then work through PRs.
