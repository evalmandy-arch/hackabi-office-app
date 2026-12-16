// Key resolution for collaboration grants (T0.4).
//
// Keyed by tenant id and key id, so several tenants can be served by one
// relay and two keys can be active at once during rotation. The control-plane
// resolver arrives in Phase 1; today the keys are static (env JSON or a file).
import crypto from "node:crypto";
import { readFileSync } from "node:fs";

/** @typedef {{ getKey(tid: string, kid: string): Promise<crypto.KeyObject | null> }} KeyResolver */

export class StaticKeyResolver {
	/**
	 * @param {Record<string, Record<string, string | crypto.KeyObject>>} keys
	 *   `{ tid: { kid: publicKey } }`; a string is base64url SPKI DER (Ed25519).
	 */
	constructor(keys = {}) {
		this.keys = keys;
	}

	async getKey(tid, kid) {
		const raw = this.keys?.[tid]?.[kid];
		if (!raw) return null;
		if (raw instanceof crypto.KeyObject) return raw;
		try {
			return crypto.createPublicKey({
				key: Buffer.from(raw, "base64url"),
				format: "der",
				type: "spki",
			});
		} catch {
			return null;
		}
	}
}

/** Parse the env JSON or the file it points at. Malformed input is a no-op. */
export function loadStaticKeys({ inline = "", file = "" } = {}) {
	const text = file ? readFileSync(file, "utf8") : inline;
	if (!text) return {};
	try {
		const parsed = JSON.parse(text);
		return parsed && typeof parsed === "object" ? parsed : {};
	} catch {
		return {};
	}
}

export function resolverFromConfig(config) {
	return new StaticKeyResolver(loadStaticKeys({ inline: config.keysInline, file: config.keysFile }));
}
