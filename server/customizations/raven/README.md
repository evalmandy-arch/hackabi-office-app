# Deep merge: Teams (Gameplan) into Chat (Raven)

Backend merge only; the original Raven (`/raven`) and Gameplan (`/g`) app pages are used unchanged.

## Model mapping (reversible Custom Fields)
| Gameplan | Raven |
|---|---|
| GP Team | Raven Workspace (`gameplan_ref="GP Team:<name>"`) |
| GP Project | Raven Channel (`is_project=1`, `project_status`, `project_due_date`, `project_lead`, `project_color`, `gameplan_ref`) |
| GP Task | Raven Message (`is_task=1`, `task_status`, `task_assignee`, `task_due_date`, `task_priority`, `gameplan_ref`) |
| GP Discussion / GP Comment | Raven Message (`is_discussion=1`, replies `is_reply=1`, `linked_message`, `gameplan_ref`) |
| GP Page | Raven Message (`is_page=1`, `content`, `gameplan_ref`) |

15 Frappe Custom Fields created by `setup_fields.py` (no upstream DocType JSON edited; delete Custom Fields to roll back). Gameplan records remain intact.

## Backend
`raven/api/teams.py` (whitelisted): `get_teams`, `create_team`, `get_projects`, `create_project`, `update_project`, `get_tasks`, `create_task`, `update_task`, `get_discussions`, `create_discussion`, `add_comment`, `get_pages`, `create_page`, `update_page`, `get_unified_home`, `migrate_gameplan` (idempotent, DocType-prefixed refs).

Migration result: 5 teams, 8 projects, 3 tasks, 1 discussion + 4 comments, 2 pages imported.

## Front door
- `suite/suite_core/desk_admin.py`: single `raven` tile named "Chat & Teams"; `registry.ts` and built `registry-BkVNOvq9.js` updated.
- nginx `/g` → 302 `/raven`.

## Verification
Launcher shows only "Chat & Teams"; `/g` redirects; Teams drawer loads migrated projects/tasks/discussions/comments/pages; task create/update/delete via drawer verified.

## Custom UI permanently removed

The operator rejected the designed Home/drawer UI. `ho_teams.mjs`,
`ho_teams.css`, the `raven.html` injection, the single merged launcher tile
and the `/g` redirect were all permanently deleted. Only the original app pages
and the reversible backend data model / `raven.api.teams.*` API remain.

## Native Raven channel/message wiring (no custom page)

Tasks and polls are now wired into Raven's original React UI:
- `raven/api/chat_stream.py::message_columns` includes `is_task`,
  `task_description`, `task_status`, `task_assignee`, `task_due_date`,
  `task_priority`, `ho_tags`, `is_bookmarked`, `is_discussion`, `is_page`.
- `packages/types/common/Message.ts` extended with the same optional fields.
- New `TaskMessageContent.tsx` renders a task card in Raven's native message
  stream (checkbox toggling `raven.api.teams.update_task`, status/priority/
  assignee/due/tags badges, bookmark star calling `toggle_bookmark`).
- `MessageContent.tsx` dispatches `is_task === 1` to `TaskMessageContent`.
- New `CreateTaskDialog.tsx` (desktop dialog + mobile bottom drawer) added to
  `ChatInput.tsx` and `MobileComposerActions.tsx` beside the existing Poll
  action; creates a task in the current channel via `raven.api.teams.create_task`.
- New Custom Field `Raven Message.task_description` keeps task descriptions
  separate from Raven's derived `content` field.
- Polls need no new UI: Raven's native `CreatePollDialog` /
  `PollMessageContent` / `raven.api.raven_poll.create_poll` and our
  `raven.api.teams.vote_poll` are fully functional in the original composer and
  message stream.

Built with `yarn build` in `apps/web` and synced `raven/public/raven` to both
containers. Verified in browser: task cards render in channel, checkbox
Done↔Open works, Create Task dialog creates a card; no custom Home UI exists.

## Consolidated Profile / You page

Chat (Raven) and Teams (Gameplan) now share ONE Profile page: Raven's native
`pages/profile/Profile.tsx`, extended with every option from both original
screens —
- Identity card: avatar upload/remove, availability + custom status, Teams bio
  and "View profile" (Gameplan `GP User Profile` slug, resolved by
  `raven.api.teams.get_profile_links`).
- Workspace: Search, Drafts, Bookmarks, Pages, Tasks, People (linking to the
  original Gameplan pages under `/g/...`), plus Raven's Later and Scheduled
  messages.
- Settings: single Appearance control (Light / Dark / System Default; writes
  both `raven-theme` and Gameplan's `theme` storage), Profile, Edit profile,
  Preferences, Teams preferences, Push notifications, Notifications,
  Communities, Emojis + Users (admin), Switch site (native), Log out.
- Teams' duplicate `/g/more` ("You") route redirects to `/raven/profile`
  (`router.ts` source + built `router-*.js`), and Gameplan's `useTheme` /
  `g.html` sync the shared theme keys.

Persistence: `/opt/home-office-src/server/raven_teams_merge/ho_ensure_customizations.sh`
is hooked into `/opt/home-office/scripts/deploy.sh` (success + rollback) and
re-applies all hotfixes, checks built assets/engines, and commits the patched
backend into the pinned local `HO_IMAGE=ho-backend:16.64-v4`.
