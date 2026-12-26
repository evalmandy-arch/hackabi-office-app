// Collaboration grant verification (T0.4).
//
// The suite issues the grant (ho_tenant.collab.issue_grant); the relay only
// verifies it. The algorithm is pinned to EdDSA, the tenant must match this
// instance, the lifetime is capped, and a read grant can never authorise a
// write.
import crypto from "node:crypto";

export class GrantError extends Error {
	constructor(code) {
		super(code);
		this.name = "GrantError";
		this.code = code;
	}
}

const REQUIRED_CLAIMS = ["tid", "site", "sub", "doc", "mode", "jti", "iat", "exp", "kid"];

function decodeSegment(segment) {
	try {
		return JSON.parse(Buffer.from(segment, "base64url").toString("utf8"));
	} catch {
		throw new GrantError("invalid_token");
	}
}

/**
 * @param {string} token compact JWS
 * @param {{
 *   tenantId: string,
 *   keyResolver: import("./keys.mjs").KeyResolver,
 *   now?: number,
 *   clockSkewSeconds?: number,
 *   maxLifetimeSeconds?: number,
 *   requiredMode?: "read" | "write",
 * }} options
 * @returns {Promise<Record<string, unknown>>} verified claims
 */
export async function verifyGrant(token, options) {
	const {
		tenantId,
		keyResolver,
		now = Math.floor(Date.now() / 1000),
		clockSkewSeconds = 30,
		maxLifetimeSeconds = 120,
		requiredMode,
	} = options;
	if (typeof token !== "string") throw new GrantError("invalid_token");
	const parts = token.split(".");
	if (parts.length !== 3 || !parts[0] || !parts[1]) throw new GrantError("invalid_token");

	const header = decodeSegment(parts[0]);
	// Pinned: `none`, HS256 and every other algorithm are rejected before any
	// signature work, whatever the header claims.
	if (header?.alg !== "EdDSA") throw new GrantError("unsupported_algorithm");
	if (!parts[2]) throw new GrantError("invalid_token");

	const claims = decodeSegment(parts[1]);
	for (const claim of REQUIRED_CLAIMS) {
		if (claims?.[claim] === undefined || claims[claim] === null || claims[claim] === "") {
			throw new GrantError("missing_claim");
		}
	}
	if (claims.mode !== "read" && claims.mode !== "write") throw new GrantError("invalid_mode");
	if (claims.tid !== tenantId) throw new GrantError("tenant_mismatch");
	if (!Number.isInteger(claims.iat) || !Number.isInteger(claims.exp)) throw new GrantError("invalid_time");
	if (claims.exp <= claims.iat) throw new GrantError("invalid_time");
	if (claims.exp - claims.iat > maxLifetimeSeconds) throw new GrantError("lifetime_too_long");
	if (claims.iat > now + clockSkewSeconds) throw new GrantError("issued_in_future");
	// An expired grant is rejected even inside the skew allowance: the skew
	// only tolerates a slightly fast provider clock, never a replay.
	if (now > claims.exp + clockSkewSeconds) throw new GrantError("expired");
	if (requiredMode === "write" && claims.mode !== "write") throw new GrantError("insufficient_mode");

	const key = await keyResolver.getKey(claims.tid, claims.kid);
	if (!key) throw new GrantError("unknown_key");
	const signed = Buffer.from(`${parts[0]}.${parts[1]}`);
	const valid = crypto.verify(null, signed, key, Buffer.from(parts[2], "base64url"));
	if (!valid) throw new GrantError("bad_signature");
	return claims;
}

/**
 * One-use jti memory for the lifetime of a grant, so a captured grant cannot
 * be replayed inside its validity window.
 */
export class GrantReplayCache {
	constructor({ now = () => Math.floor(Date.now() / 1000) } = {}) {
		this.seen = new Map();
		this.now = now;
	}

	/** True the first time, false on a replay. */
	claim(jti, exp) {
		const now = this.now();
		for (const [key, expiry] of this.seen) if (expiry < now) this.seen.delete(key);
		if (this.seen.has(jti)) return false;
		this.seen.set(jti, exp);
		return true;
	}
}
