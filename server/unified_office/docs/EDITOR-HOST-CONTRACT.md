# Native editor host contract (Vue/Frappe Suite ↔ extracted editors)

All editors must be mounted as same-origin in-page editor elements in the existing Suite route. The host owns identity, resource selection, permissions, navigation, notifications and server persistence. The editor owns format-specific editing UX inside its canvas/ribbon.

## Required host props / events

```ts
export interface OfficeEditorSession {
  resourceType: 'Writer Document' | 'Sheet' | 'File' | 'Presentation';
  resourceId: string;
  revision: string;
  fileName?: string;
  mimeType?: string;
  mode: 'edit' | 'view' | 'comment';
  theme: 'light' | 'dark' | 'system';
  locale: string;
  user: { id: string; displayName: string; avatarUrl?: string };
  scopedSessionToken: string; // short-lived; never a Drive/S3 credential
}

export interface OfficeEditorHostEvents {
  ready: { capabilities: string[] };
  dirty: { dirty: boolean };
  save: { bytes: Uint8Array; mimeType: string; expectedRevision: string; idempotencyKey: string };
  comment: { payload: unknown };
  selection: { payload: unknown };
  error: { code: string; message: string; recoverable: boolean };
  close: {};
}
```

This is a proposed host contract, not an existing Frappe API. Implement it through a shared TypeScript package and tests before integrating editor source.

## Lifecycle

1. Suite route resolves the existing Suite resource (`Writer Document`, `Sheet`, or Drive `File`) using the existing API and permission checks.
2. Frappe creates a short-lived editor session for a specific resource, user, tenant, mode and revision.
3. The host mounts the editor element and passes serialized initial state or an authorized byte stream.
4. Editor emits dirty/save events. Host calls existing Suite save/version APIs through an adapter.
5. Server validates permission and `expectedRevision` (compare-and-swap), stores a new revision or collaboration op/snapshot, and returns a new revision ID.
6. Host acknowledges the save and updates the current revision; if revision mismatch, show conflict/recovery UI and never overwrite.
7. Unmount editor, dispose listeners, collaboration providers, workers and object URLs on route leave.

## Security

- The editor receives no raw storage secret and no broad session cookie.
- Short-lived token must be bound to resource ID, user ID, tenant/site, permission mode and expiry.
- Every save/download/comment/WS connection rechecks authorization.
- Do not rely on hiding toolbar controls as permission enforcement.
- Sanitize pasted/imported HTML and inspect Office ZIPs under bounded decompression limits.
- AI tools use the same user-authorized read/write service, not direct object-store access.
