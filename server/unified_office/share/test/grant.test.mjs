import assert from "node:assert/strict";
import { describe, it } from "node:test";
import { GrantError, GrantReplayCache, verifyGrant } from "../lib/grant.mjs";
import { StaticKeyResolver } from "../lib/keys.mjs";
import { baseClaims, newKeyPair, publicKeyB64, signGrant } from "./helpers.mjs";

const keyA = newKeyPair();
const keyB = newKeyPair();
const keyA2 = newKeyPair();
const now = 1_800_000_000;
const resolver = new StaticKeyResolver({
	t_tenant_a: { k1: publicKeyB64(keyA.publicKey), k2: publicKeyB64(keyA2.publicKey) },
	t_tenant_b: { k1: publicKeyB64(keyB.publicKey) },
});
const verify = (token, overrides = {}) =>
	verifyGrant(token, { tenantId: "t_tenant_a", keyResolver: resolver, now, ...overrides });

const claims = (overrides = {}) =>
	baseClaims({ iat: now, exp: now + 90, ...overrides });

describe("grant verification", () => {
	it("accepts a grant from this tenant", async () => {
		const verified = await verify(signGrant(keyA.privateKey, claims()));
		assert.equal(verified.tid, "t_tenant_a");
	});

	it("rejects tenant A's token at B's relay and B's at A's", async () => {
		const tokenA = signGrant(keyA.privateKey, claims({ tid: "t_tenant_a" }));
		const tokenB = signGrant(keyB.privateKey, claims({ tid: "t_tenant_b" }));
		await assert.rejects(verify(tokenA, { tenantId: "t_tenant_b" }), { code: "tenant_mismatch" });
		await assert.rejects(verify(tokenB, { tenantId: "t_tenant_a" }), { code: "tenant_mismatch" });
	});

	it("rejects a replay after expiry", async () => {
		const token = signGrant(keyA.privateKey, claims({ exp: now + 30 }));
		await assert.rejects(verify(token, { now: now + 30 + 31 }), { code: "expired" });
	});

	it("rejects alg=none and a wrong algorithm", async () => {
		const none = `${Buffer.from('{"alg":"none"}').toString("base64url")}.${Buffer.from(
			JSON.stringify(claims()),
		).toString("base64url")}.`;
		await assert.rejects(verify(none), { code: "unsupported_algorithm" });
		await assert.rejects(verify(signGrant(keyA.privateKey, claims(), { alg: "HS256" })), {
			code: "unsupported_algorithm",
		});
	});

	it("rejects a token lifetime above the cap", async () => {
		await assert.rejects(verify(signGrant(keyA.privateKey, claims({ exp: now + 121 }))), {
			code: "lifetime_too_long",
		});
	});

	it("rejects a tid mismatch even with a valid signature", async () => {
		const token = signGrant(keyA.privateKey, claims({ tid: "t_tenant_b" }));
		await assert.rejects(verify(token), { code: "tenant_mismatch" });
	});

	it("a read grant cannot write", async () => {
		const token = signGrant(keyA.privateKey, claims({ mode: "read" }));
		await assert.rejects(verify(token, { requiredMode: "write" }), { code: "insufficient_mode" });
		const write = signGrant(keyA.privateKey, claims({ mode: "write" }));
		assert.equal((await verify(write, { requiredMode: "write" })).mode, "write");
	});

	it("supports two active keys during rotation", async () => {
		const oldToken = signGrant(keyA.privateKey, claims({ kid: "k1" }));
		const newToken = signGrant(keyA2.privateKey, claims({ kid: "k2" }));
		assert.equal((await verify(oldToken)).kid, "k1");
		assert.equal((await verify(newToken)).kid, "k2");
		await assert.rejects(verify(signGrant(keyA.privateKey, claims({ kid: "k9" }))), {
			code: "unknown_key",
		});
	});

	it("rejects a tampered payload", async () => {
		const token = signGrant(keyA.privateKey, claims());
		const [header, , signature] = token.split(".");
		const tampered = Buffer.from(JSON.stringify(claims({ sub: "mallory@example.com" }))).toString("base64url");
		await assert.rejects(verify(`${header}.${tampered}.${signature}`), { code: "bad_signature" });
	});

	it("rejects a signature from another key", async () => {
		await assert.rejects(verify(signGrant(keyB.privateKey, claims())), { code: "bad_signature" });
	});

	it("rejects malformed timestamps and missing claims", async () => {
		await assert.rejects(verify(signGrant(keyA.privateKey, claims({ iat: "soon" }))), {
			code: "invalid_time",
		});
		const { jti, ...withoutJti } = claims();
		await assert.rejects(verify(signGrant(keyA.privateKey, withoutJti)), { code: "missing_claim" });
	});
});

describe("reconnect", () => {
	it("must present a new grant: the same token is single-use", async () => {
		const cache = new GrantReplayCache({ now: () => now });
		const token = signGrant(keyA.privateKey, claims());
		const first = await verify(token);
		assert.equal(cache.claim(first.jti, first.exp), true);
		// A reconnect inside the 90 s lifetime with the same token is a replay;
		// the client re-requests a grant for every connection (share-provider
		// credentialsFor never caches).
		const second = await verify(token);
		assert.equal(cache.claim(second.jti, second.exp), false);
	});
});

describe("replay cache", () => {
	it("accepts a jti once and forgets it after expiry", () => {
		let current = now;
		const cache = new GrantReplayCache({ now: () => current });
		assert.equal(cache.claim("j1", now + 90), true);
		assert.equal(cache.claim("j1", now + 90), false);
		current = now + 91;
		assert.equal(cache.claim("j1", now + 90), true);
	});
});
