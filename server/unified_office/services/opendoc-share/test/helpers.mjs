import crypto from "node:crypto";

export function newKeyPair() {
	return crypto.generateKeyPairSync("ed25519");
}

export function publicKeyB64(publicKey) {
	// SPKI DER, base64url: the format StaticKeyResolver parses.
	return publicKey.export({ format: "der", type: "spki" }).toString("base64url");
}

export function signGrant(privateKey, claims, { alg = "EdDSA", kid } = {}) {
	const header = Buffer.from(JSON.stringify({ alg, typ: "JWT", ...(kid ? { kid } : {}) })).toString("base64url");
	const payload = Buffer.from(JSON.stringify(claims)).toString("base64url");
	const signature =
		alg === "EdDSA"
			? crypto.sign(null, Buffer.from(`${header}.${payload}`), privateKey).toString("base64url")
			: Buffer.from("not-a-real-signature").toString("base64url");
	return `${header}.${payload}.${signature}`;
}

export function baseClaims(overrides = {}) {
	const now = Math.floor(Date.now() / 1000);
	return {
		tid: "t_tenant_a",
		site: "https://a.localtest.me",
		sub: "ada@example.com",
		doc: "Drive File:file-1",
		mode: "read",
		jti: crypto.randomUUID(),
		iat: now,
		exp: now + 90,
		kid: "k1",
		...overrides,
	};
}
