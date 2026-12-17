# Drive adapter

One interface between the engines, the relay and the grant route, and Drive.

## The problem it solves

Today the relay calls Drive directly in several places
(`suite.drive.api.unified.collab_access` from `frappeAuth`), the grant route
calls Drive again through `ho_tenant.collab.issue_grant`, and the engines talk
to the relay. Three callers, two different Drive entry points, no single place
to change when Drive's API moves.

## Interface

`server/unified_office/share/lib/drive-adapter.mjs`:

```ts
export interface DriveAdapter {
  // Identity + permission for one file, from the user's own session cookie.
  authorize(cookie: string, fileId: string): Promise<{
    user: string; fullName: string; role: "editor" | "viewer"; canEdit: boolean;
  } | null>;
  // Collaboration snapshot (the engine's JSON), tenant-scoped on disk.
  readSnapshot(fileId: string): Promise<Uint8Array | null>;
  writeSnapshot(fileId: string, bytes: Uint8Array, revision: number): Promise<void>;
  listVersions(fileId: string): Promise<Version[]>;
  saveVersion(fileId: string, bytes: Uint8Array, meta: VersionMeta): Promise<string>;
}
```

Implementations:
- `FrappeDriveAdapter` - HTTP to the tenant's own Frappe site with the user's
  cookie and `X-Frappe-Site-Name` (the only code allowed to name a Drive
  endpoint).
- `FakeDriveAdapter` - tests.

The **grant route** keeps its own path: `ho_tenant.collab.issue_grant` asks
Frappe for the document permission (`doc.check_permission`) before signing.
The adapter does not mint grants; it only answers identity, snapshots and
versions. That keeps permission decisions in Frappe.

## Tenant storage prefix

Snapshots and revisions live under `tenants/<tid>/collab/<doctype>/<name>/`
(`share/lib/rooms.mjs`). Drive bytes never live there: the room stores the
collab snapshot only, and the tenant id comes from the verified grant or the
instance config, never from a request parameter. A path that does not parse
back to the same tenant is rejected.

## Contract tests

For every adapter method, run the same suite against `FakeDriveAdapter` and
(where a scratch site exists) `FrappeDriveAdapter`:

- authorize: unknown file -> null; no permission -> null; editor/viewer roles.
- snapshot: missing -> null; round-trip bytes; revision monotonic.
- versions: list order, paging, save returns an id.
- errors: 401/403/404/timeout map to null or a typed error, never a crash.

## Lint against direct Drive access

A gate check (to add to `collab_verify.sh` with the adapter) fails when any file
under `server/unified_office/share/` except `lib/drive-adapter.mjs` mentions
`suite.drive` or `/api/method/suite.drive`. That keeps the adapter the only
door, so a Drive API change is a one-file change.
