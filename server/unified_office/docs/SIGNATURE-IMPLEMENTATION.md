# Sign and PDF signature implementation plan

Primary reusable engine: `CasualOffice/openseal` at the pinned commit in `upstreams/upstreams.lock.json`. It is Apache-2.0 and explicitly marked pre-alpha in its README. Its Cargo workspace already separates PDF, crypto, fields, verification, flattening, sealing, audit, certificate, workflow, SDK/WASM and service/keyd/server crates.

## Extract first

- `crates/casual-sign-model`: envelope/recipient/field model.
- `crates/casual-sign-pdf`: PDF access and form handling.
- `crates/casual-sign-fields`: field placement, types and constraints.
- `crates/casual-sign-crypto`: CMS/cryptographic operations.
- `crates/casual-sign-certificate`: certificate lifecycle and validation.
- `crates/casual-sign-verify`: verification engine.
- `crates/casual-sign-seal`: PDF/PAdES sealing.
- `crates/casual-sign-audit`: hash-chained evidence/audit operations.
- `crates/casual-sign-workflow`: routing/signing state machine.
- `crates/casual-sign-sdk` / `wasm`: supported embeddable interfaces.
- `server/casual-sign-secrets`, `keyd`, `worker`, `server`: isolate signing key operations and async sealing.

Use Casual Docs `packages/react/src/signing/` for in-document signature appearance, drawn/typed/uploaded signature field UX and anchors only where it is genuinely useful. It is not a cryptographic digital signature implementation.

## Frappe integration

Create the Sign app route inside Suite's `frontend/src/apps/sign/`. Add server metadata (e.g., `Signing Envelope`, `Signing Recipient`, `Signing Event`, `Signing Template`) in the Suite app or a backend companion app. Link each envelope to a Drive `File` record and immutable revision. Store only key identifiers/certificate metadata in Frappe, never private key material.

All signers must be bound to Frappe identity/guest invite/verification policy; external signers receive scoped single-envelope tokens. Signing state transitions must be server-side and idempotent.

## Must-have capability matrix

| Capability | Reuse candidate | Production gate |
|---|---|---|
| Draw/typed/uploaded appearance, initials, stamps | Casual Docs signing UX + OpenSeal fields | Field anchoring, audit and document revision tested |
| Text/date/checkbox/radio/dropdown fields | OpenSeal fields | Schema validation, flattening, rendering fidelity |
| Multi-recipient, ordered/parallel signing | OpenSeal workflow | Auth, invitation token, replay, expiry and reassignment tests |
| Signer identity and consent | OpenSeal + Frappe identity policy | Legal/privacy policy and identity assurance defined |
| Certificate-based PDF digital signature | OpenSeal crypto/seal/certificate | Independent PAdES validation, no key leakage |
| PAdES B-B/B-T/B-LT/B-LTA as supported | OpenSeal | Each profile validated using independent implementations |
| Trusted timestamp | OpenSeal timestamp integration | RFC 3161 TSA trust/validation and failure behavior |
| OCSP/CRL | OpenSeal verification | Revocation freshness and offline evidence tests |
| HSM/KMS/PKCS#11 | OpenSeal keyd/service boundary | Production key provider, access policies, rotation and backup |
| Completion certificate/evidence bundle | OpenSeal audit/workflow | Tamper-evident evidence and reproducible validation |
| Verify after signed revisions | OpenSeal verify | Detect modifications and preserve all earlier signatures |

## Safety requirements

- Signing service is isolated from web editor and general app workers.
- Private keys never leave HSM/KMS or hardened key service.
- Frappe cannot read private keys; it sends an authorized signing request with a scoped job ID.
- PDF parser is sandboxed with size, recursion, decompression and CPU limits.
- Audit log is append-only, tenant-scoped and hash-chained.
- Original source PDF and every final signed PDF are immutable Drive revisions.
- Verify with at least one independent implementation and real reader applications.
- Pre-alpha status means production signing is disabled until these gates pass.


## Independent verification dependency

Pin `MatthiasValvekens/pyHanko` at `0ff50825da1aff67ca36866b00f80c3988b36272` (MIT) as an independent verification/test oracle for signatures produced by OpenSeal. Use it to validate CMS/PAdES structure, trust paths, timestamps and revocation evidence against known fixtures. Keep signing-key operations in OpenSeal's isolated keyd/HSM/KMS boundary. Independent validation should be performed by at least one implementation not sharing OpenSeal's signing code path.
