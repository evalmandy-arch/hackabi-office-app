import assert from "node:assert/strict";
import { describe, it } from "node:test";
import { redactError, redactGrant } from "../lib/redact.mjs";

const TOKEN = "eyJhbGciOiJFZERTQSJ9.eyJ0aWQiOiJ0X2EifQ.c2ln";

describe("grant redaction", () => {
	it("removes a grant from a URL", () => {
		const line = `GET /collab/rooms/t_a:Drive File:f1?grant=${TOKEN}&x=1`;
		const redacted = redactGrant(line);
		assert.equal(redacted, "GET /collab/rooms/t_a:Drive File:f1?grant=[redacted]&x=1");
		assert.ok(!redacted.includes(TOKEN));
	});

	it("handles several grants and quoted forms", () => {
		const text = `a?grant=${TOKEN} b grant=${TOKEN} "grant=${TOKEN}"`;
		const redacted = redactGrant(text);
		assert.ok(!redacted.includes(TOKEN));
		assert.equal((redacted.match(/\[redacted\]/g) || []).length, 3);
	});

	it("leaves lines without a grant alone", () => {
		assert.equal(redactGrant("GET /collab/rooms/x"), "GET /collab/rooms/x");
		assert.equal(redactGrant(undefined), "");
	});

	it("redacts an error stack", () => {
		const error = new Error(`fetch failed for https://a.example/collab/rooms/x?grant=${TOKEN}`);
		const redacted = redactError(error);
		assert.ok(!redacted.includes(TOKEN));
		assert.ok(redacted.includes("fetch failed"));
	});
});
