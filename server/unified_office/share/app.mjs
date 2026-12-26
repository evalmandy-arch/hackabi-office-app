#!/usr/bin/env node
// Collaboration service for the OpenDoc engine on a tenant's domain.
//
// The engine (client) is a pure CRDT over WebSocket; this service is the
// other half: rooms, document storage and Frappe-authenticated grants.
//
// Trust boundaries:
//   - Every request requiring authority asks Frappe what the calling user is
//     allowed to do with the named Drive File. Frappe owns identity and
//     file permissions; this service never decides on its own.
//   - Room records and snapshots live on this host in a volume. Frappe never
//     stores snapshots; the relay never sees a user's cookie.
//   - The relay holds no document. It orders chunks. Cursor positions are
//     presence data and never leave this process.
//
// Runs as a single non-root process. Not a full product; a production-lite
// bridge until rooms gain first-class residence inside Drive.

import crypto from "node:crypto";
import { execFileSync, spawn } from "node:child_process";
import { createReadStream, mkdirSync, readFileSync, existsSync, rmSync, readdirSync, readFileSync as readFileSyncOnce } from "node:fs";
import { atomicWrite } from "./atomic.mjs";
import { redactError, redactGrant } from "./lib/redact.mjs";
import http from "node:http";
import net from "node:net";
import { resolve } from "node:path";
import { frappeHeaders, relayConfig, requireConfig } from "./lib/config.mjs";
import { GrantError, GrantReplayCache, verifyGrant } from "./lib/grant.mjs";
import { resolverFromConfig } from "./lib/keys.mjs";
import { parseRoomId, roomDir } from "./lib/rooms.mjs";
import { attachSessionWindow } from "./lib/session.mjs";

// Per-instance configuration (T0.4): no fixed host or site name.
const CONFIG = requireConfig(relayConfig());
const ROOMS = CONFIG.storageRoot;
const PORT = Number(process.env.PORT || 8100);
const FRAPPE_BASE = CONFIG.frappeBase;
const SITE_NAME = CONFIG.siteName;
const FRAPPE_HEADERS = frappeHeaders(CONFIG);
const PUBLIC_BASE = CONFIG.publicBase;
const COLLAB_PREFIX = CONFIG.collabPrefix;
const RELAY_BIN = process.env.RELAY_BIN || "/usr/local/bin/opendoc-relay";
const KEY_RESOLVER = resolverFromConfig(CONFIG);
const REPLAY = new GrantReplayCache();
const MAX_BYTES = 32 * 1024 * 1024;
const MAX_VERSIONS = 200;
const MAX_PAGE = 50;

mkdirSync(ROOMS, { recursive: true });
mkdirSync(resolve(ROOMS, "keys"), { recursive: true });
mkdirSync(resolve(ROOMS, "rooms"), { recursive: true });

const PRIVATE_KEY_PATH = resolve(ROOMS, "keys", "private.der");
const PUBLIC_KEY_PATH = resolve(ROOMS, "keys", "public.der");

function keyPair() {
	if (!existsSync(PRIVATE_KEY_PATH) || !existsSync(PUBLIC_KEY_PATH)) {
		const pair = crypto.generateKeyPairSync("ed25519");
		atomicWrite(PRIVATE_KEY_PATH, pair.privateKey.export({ format: "der", type: "pkcs8" }));
		atomicWrite(PUBLIC_KEY_PATH, pair.publicKey.export({ format: "der", type: "spki" }));
	}
	return {
		privateKey: crypto.createPrivateKey({ key: readFileSync(PRIVATE_KEY_PATH), format: "der", type: "pkcs8" }),
		publicKey: crypto.createPublicKey({ key: readFileSync(PUBLIC_KEY_PATH), format: "der", type: "spki" }),
	};
}
const keys = keyPair();
const publicKeyB64Url = keys.publicKey
	.export({ format: "jwk" })
	.x.replace(/\+/g, "-")
	.replace(/\//g, "_")
	.replace(/=+$/g, "");

function b64url(value) {
	return Buffer.from(value).toString("base64url");
}
function grantFor(roomId, person, role) {
	const claims = {
		sub: person.user,
		name: person.full_name || person.user,
		aud: new URL(`${PUBLIC_BASE}${COLLAB_PREFIX}/rooms/${roomId}`).href,
		exp: Math.floor(Date.now() / 1000) + 600,
		role,
	};
	const signed = `${b64url(JSON.stringify({ alg: "EdDSA", typ: "JWT" }))}.${b64url(JSON.stringify(claims))}`;
	return `${signed}.${b64url(crypto.sign(null, Buffer.from(signed), keys.privateKey))}`;
}

async function frappeJson(path, cookie, init = {}) {
	if (process.env.DEBUG_AUTH) {
		console.log('[auth] calling', path, 'cookieLen=', (cookie || '').length, 'cookieHead=', (cookie || '').slice(0, 40));
	}
	const fullCookie = cookie || ""
	const response = await fetch(`${FRAPPE_BASE}/api/method/${path}`, {
		...init,
		headers: { Cookie: fullCookie, ...FRAPPE_HEADERS, ...(init.headers || {}) },
	});
	if (process.env.DEBUG_AUTH) {
		const text = await response.text();
		console.log('[auth] status', response.status, 'body-head', text.slice(0, 200));
		try {
			return { status: response.status, body: text ? JSON.parse(text) : null };
		} catch {
			return { status: response.status, body: null };
		}
	}
	const text = await response.text();
	try {
		return { status: response.status, body: text ? JSON.parse(text) : null };
	} catch {
		return { status: response.status, body: null };
	}
}

async function frappeAuth(cookie, fileId) {
	const response = await frappeJson(`suite.drive.api.unified.collab_access?file=${encodeURIComponent(fileId)}`, cookie);
	if (response.status !== 200 || !response.body?.message) return null;
	return response.body.message;
}

/**
 * Verify a suite-issued collaboration grant for one room.
 * Returns the claims, or null when there is no grant to verify.
 */
async function verifyRoomGrant(token, roomId) {
	if (!token) return null;
	const claims = await verifyGrant(token, {
		tenantId: CONFIG.tenantId,
		keyResolver: KEY_RESOLVER,
		clockSkewSeconds: CONFIG.clockSkewSeconds,
		maxLifetimeSeconds: CONFIG.grantMaxLifetimeSeconds,
	});
	if (!REPLAY.claim(claims.jti, claims.exp)) throw new GrantError("replayed_grant");
	// The grant names one document; the room must be that document.
	const [doctype, ...rest] = String(claims.doc).split(":");
	const expected = parseRoomId(roomId);
	if (!expected || expected.tid !== claims.tid || expected.doctype !== doctype || expected.name !== rest.join(":")) {
		throw new GrantError("room_mismatch");
	}
	return claims;
}

/** Suite grant for a cookie-authenticated user, minted by ho_tenant. */
async function issueSuiteGrant(cookie, roomId, mode) {
	const [doctype, ...rest] = roomId.split(":");
	const response = await frappeJson(
		"ho_tenant.collab.issue_grant",
		cookie,
		{
			method: "POST",
			headers: { "Content-Type": "application/json" },
			body: JSON.stringify({ doctype, name: rest.join(":"), mode }),
		},
	);
	if (response.status !== 200 || !response.body?.message) return null;
	return response.body.message;
}

async function bytes(request) {
	const chunks = [];
	let total = 0;
	for await (const chunk of request) {
		total += chunk.length;
		if (total > MAX_BYTES) throw new Error("Document exceeds the 32 MiB limit.");
		chunks.push(chunk);
	}
	return Buffer.concat(chunks);
}

async function sendJson(response, status, body) {
	response.writeHead(status, { "Content-Type": "application/json", "Cache-Control": "no-store" });
	response.end(JSON.stringify(body));
}

function intentFor(cookie) {
	const raw = /(?:^|;\s*)sid=([^;]+)/.exec(cookie || "");
	return raw?.[1] ?? null;
}

function roomPath(roomId) {
	// Tenant rooms: tenants/<tid>/collab/<doctype>/<name>. Link rooms created by
	// the engines keep their opaque key and the legacy directory.
	const parsed = parseRoomId(roomId);
	if (parsed) return roomDir(ROOMS, parsed.tid, parsed.doctype, parsed.name);
	return resolve(ROOMS, "rooms", roomId);
}
function journalPath(roomId) {
	return resolve(roomPath(roomId), "journal");
}
function seedPath(roomId) {
	return resolve(roomPath(roomId), "seed.json");
}
function snapshotPath(roomId) {
	return resolve(roomPath(roomId), "snapshot.json");
}
function versionsPath(roomId) {
	return resolve(roomPath(roomId), "versions");
}
function versionsIndexPath(roomId) {
	return resolve(roomPath(roomId), "versions.json");
}
function documentFactsPath(roomId) {
	return resolve(roomPath(roomId), "document.json");
}

// A ROOM'S DOCUMENT FORMAT IS A PROPERTY OF THE ROOM, NOT OF THE BYTES IT STORES.
//
// What a room holds is the engine's collab snapshot: JSON, whatever the file in
// Drive is. A reader who believed the bytes would describe a `.docx` as JSON and
// offer a Save that writes JSON into the `.docx` — which is exactly what the two
// tabs of one room did, one reporting `text.plain` and the other
// `org.casualoffice.normalized-json`. So the client that mints the share says
// which format it will write, this service keeps that beside the snapshot, and
// every reader is told on the way in.
//
// Not a link parameter: links are copied, trimmed and pasted into chat, and a
// link that lost its `format` would silently save the storage form. The snapshot
// response is what every reader fetches anyway, and it is the same for everyone.
//
// `document.json` is written on room creation and rewritten when a share is
// re-minted, so a room created before this existed simply has no facts and the
// bytes decide — the behaviour every build has today.
const FORMAT_PATTERN = /^[A-Za-z0-9][A-Za-z0-9._-]{0,79}$/;
const NAME_LIMIT = 255;

/** Percent-safe header text: the engine's `declaredDocumentFacts` decodes it, and
 *  a name in any language has to survive an HTTP header. */
function headerText(value) {
	return encodeURIComponent(value);
}

function readDocumentFacts(roomId) {
	const stored = readJsonSafe(documentFactsPath(roomId), null);
	if (!stored || typeof stored !== "object") return { format: "", name: "" };
	return {
		// An unknown or malformed id is dropped rather than replayed: the engine
		// would refuse it anyway, and an empty header says "let the bytes decide".
		format: typeof stored.format === "string" && FORMAT_PATTERN.test(stored.format) ? stored.format : "",
		name: typeof stored.name === "string" ? stored.name.slice(0, NAME_LIMIT) : "",
	};
}

/** The facts a share request carries, cleaned. Both are optional: a client that
 *  says nothing gets the old behaviour rather than a guess. */
function factsFromRequest(url) {
	const format = (url.searchParams.get("format") || "").trim();
	const name = (url.searchParams.get("name") || "")
		// A control character in a name is never the user's intent, and one that
		// reached a header would be a header injection attempt.
		.replace(/[\u0000-\u001f\u007f]/g, "")
		.trim();
	return {
		format: FORMAT_PATTERN.test(format) ? format : "",
		name: name.slice(0, NAME_LIMIT),
	};
}

function writeDocumentFacts(roomId, facts) {
	atomicWrite(documentFactsPath(roomId), JSON.stringify({ format: facts.format, name: facts.name }));
}
const relayChildren = new Map();

async function ensureRelay(roomId) {
	const existing = relayChildren.get(roomId);
	if (existing) return existing;
	const bin = RELAY_BIN;
	if (!existsSync(bin)) throw new Error("relay binary missing at " + RELAY_BIN);
	const port = await getFreePort();
	// Link rooms run the relay in open `editor` mode: exactly the engines'
	// own model — anyone with the link edits while a member is in the room.
	// Grant-controlled rooms keep the EdDSA ceremony.
	const spawnArgs = isAnonRoom(roomId)
		? ["serve", journalPath(roomId), `127.0.0.1:${port}`, "editor"] // ho-host-allow: loopback to the local relay child
		: ["serve", journalPath(roomId), `127.0.0.1:${port}`, "granted", publicKeyB64Url, `${PUBLIC_BASE}${COLLAB_PREFIX}/rooms/${roomId}`]; // ho-host-allow: loopback to the local relay child
	const child = spawn(bin, spawnArgs, { stdio: ["ignore", "pipe", "pipe"] });
	child.stdout.on("data", (data) => process.stdout.write(`relay[${roomId}] ${redactGrant(data)}`));
	child.stderr.on("data", (data) => process.stderr.write(`relay[${roomId}] ${redactGrant(data)}`));
	relayChildren.set(roomId, { child, port });
	child.on("exit", () => relayChildren.delete(roomId));
	await new Promise((done, reject) => {
		const deadline = setTimeout(() => {
			relayChildren.delete(roomId);
			child.kill();
			reject(new Error("relay startup timed out"));
		}, 10000);
		child.stdout.on("data", function listener(data) {
			const text = String(data);
			if (text.includes("relaying")) {
				clearTimeout(deadline);
				done();
			}
		});
		child.once("error", (error) => {
			clearTimeout(deadline);
			relayChildren.delete(roomId);
			reject(error);
		});
	});
	return { child, port };
}
function getFreePort() {
	return new Promise((done, fail) => {
		const listener = net.createServer();
		listener.once("error", fail);
		listener.listen(0, "127.0.0.1", () => { // ho-host-allow: loopback to the local relay child
			const port = listener.address().port;
			listener.close(() => done(port));
		});
	});
}

function roomForFile(fileId) {
	// mkdir acts as the room-existence marker.
	const dir = resolve(roomPath(fileId));
	if (!existsSync(dir)) return null;
	return dir;
}

async function createRoom(fileId, seed) {
	const dir = resolve(roomPath(fileId));
	mkdirSync(dir, { recursive: true });
	mkdirSync(resolve(dir, "versions"), { recursive: true });
	const journal = resolve(dir, "journal");
	if (!existsSync(journal)) {
		const created = spawn(RELAY_BIN, ["create", journal], { stdio: ["ignore", "pipe", "pipe"] });
		await new Promise((done, reject) => {
			created.once("exit", (code) => (code === 0 ? done() : reject(new Error(`opendoc-relay create exited with ${code}`))));
			created.once("error", reject);
		});
	}
	const seedPath = resolve(dir, "seed.json");
	const snapshotPath = resolve(dir, "snapshot.json");
	atomicWrite(seedPath, seed);
	atomicWrite(snapshotPath, seed);
	atomicWrite(resolve(dir, "versions.json"), JSON.stringify([]));
	return dir;
}

function readRoomState(roomId) {
	const dir = resolve(roomPath(roomId));
	if (!existsSync(dir)) return null;
	return dir;
}

function readSnapshot(roomId) {
	const path = resolve(roomPath(roomId), "snapshot.json");
	if (!existsSync(path)) return null;
	const raw = readFileSync(path);
	return raw;
}
async function snapshotRevision(roomId) {
	// Monotonic revision counter on disk; bump happens on publish.
	const path = resolve(roomPath(roomId), "snapshot.revision");
	try {
		const raw = readFileSync(path, "utf8").trim();
		const n = Number(raw);
		return Number.isFinite(n) ? n : 0;
	} catch {
		return 0;
	}
}


async function startServer() {
	const server = http.createServer(async (request, response) => {
		try {
			const cookie = request.headers.cookie || "";
			const url = new URL(request.url, `http://${request.headers.host || "localhost"}`); // ho-host-allow: URL parse fallback, never a connection target
			const path = url.pathname;

			if (path === "/healthz") {
				return sendJson(response, 200, { ok: true, rooms: countRooms() });
			}

			const fileId = url.searchParams.get("file");
			if (path === "/api/shares" && request.method === "POST" && fileId) {
				const auth = await frappeAuth(cookie, fileId);
				if (!auth) return sendJson(response, 403, { error: "no access to this file" });
				if (auth.role !== "editor") return sendJson(response, 403, { error: "only editors may share" });
				const body = await bytes(request);
				const seed = body;
				// Monolithic collab source: a same-origin DOCX read is what the editor stores.
				// Persist the exact collabSnapshot JSON bytes.
				const parsed = JSON.parse(seed.toString("utf8"));
				if (parsed?.collabSnapshotVersion !== 1) throw new Error("malformed collab snapshot");
				const dir = await createRoom(fileId, seed);
				// The format this room will be read and saved as, minted here by the
				// only client that still knows it: the one holding the real file.
				writeDocumentFacts(fileId, factsFromRequest(url));
				const base = `${PUBLIC_BASE}${COLLAB_PREFIX}`;
				const room = `${base.replace(/^http/, "ws")}/rooms/${fileId}`;
				return sendJson(response, 200, {
					room,
					documentUrl: `${base}/api/shares/${fileId}/snapshot`,
					revision: await snapshotRevision(fileId),
				});
			}

			const snapshotMatch = /^\/api\/shares\/([^/]+)\/snapshot$/.exec(path);
			if (snapshotMatch) {
				const id = snapshotMatch[1];
				const auth = await frappeAuth(cookie, id);
				if (!auth) return sendJson(response, 403, { error: "no access to this file" });
				if (request.method === "GET") {
					const snapshot = readSnapshot(id);
					if (!snapshot) return sendJson(response, 404, { error: "snapshot not found" });
					const facts = readDocumentFacts(id);
					const headers = {
						"Content-Type": "application/json",
						"Cache-Control": "no-store",
						"X-Document-Revision": String(await snapshotRevision(id)),
					};
					// What the bytes cannot say: the format this document IS and the name
					// it has. Absent when the room predates them, and then the engine
					// detects from the bytes exactly as it always did.
					if (facts.format) headers["X-Document-Format"] = headerText(facts.format);
					if (facts.name) headers["X-Document-Name"] = headerText(facts.name);
					response.writeHead(200, headers);
					return response.end(snapshot);
				}
				if (request.method === "POST" && auth.role === "editor") {
					const body = await bytes(request);
					const parsed = JSON.parse(body.toString("utf8"));
					if (parsed?.collabSnapshotVersion !== 1) throw new Error("malformed collab snapshot");
					atomicWrite(resolve(roomPath(id), "snapshot.json"), body);
					try {
						const current = Number(readFileSync(resolve(roomPath(id), "snapshot.revision"), "utf8").trim());
						const next = (Number.isFinite(current) ? current : 0) + 1;
						atomicWrite(resolve(roomPath(id), "snapshot.revision"), String(next));
					} catch {
						atomicWrite(resolve(roomPath(id), "snapshot.revision"), "1");
					}
					response.writeHead(204);
					return response.end();
				}
				return sendJson(response, 405, { error: "method not allowed" });
			}

			const versionsMatch = /^\/api\/shares\/([^/]+)\/versions$/.exec(path);
			const versionOneMatch = versionsMatch ? null : /^\/api\/shares\/([^/]+)\/versions\/([^/]+)$/.exec(path);
			if (versionsMatch || versionOneMatch) {
				const id = (versionsMatch || versionOneMatch)[1];
				const auth = await frappeAuth(cookie, id);
				if (!auth) return sendJson(response, 403, { error: "no access to this file" });
				if (versionOneMatch) {
					const versionId = decodeURIComponent(versionOneMatch[2]);
					const p = versionPath(id, versionId);
					if (!existsSync(p)) return sendJson(response, 404, { error: "version not found" });
					return sendBuffer(response, 200, readFileSync(p), { "Content-Type": "application/json" });
				}
				if (request.method === "GET") {
					const list = readJsonSafe(resolve(roomPath(id), "versions.json"), []);
					const MAX_PAGE_TIGHT = Math.min(MAX_PAGE, Number(url.searchParams.get("limit") || 25));
					const before = url.searchParams.get("before");
					const ordered = [...list].reverse();
					const start = before ? ordered.findIndex((v) => v.id === before) + 1 : 0;
					const page = ordered.slice(start, start + MAX_PAGE_TIGHT);
					return sendJson(response, 200, { versions: page, more: start + MAX_PAGE_TIGHT < ordered.length });
				}
				if (request.method === "POST" && auth.role === "editor") {
					const revision = Number(url.searchParams.get("revision"));
					const name = (url.searchParams.get("name") || "").slice(0, 120);
					const body = await bytes(request);
					const parsed = JSON.parse(body.toString("utf8"));
					if (parsed?.collabSnapshotVersion !== 1) throw new Error("malformed collab snapshot");
					const idv = crypto.randomUUID();
					mkdirSync(resolve(roomPath(id), "versions"), { recursive: true });
					atomicWrite(resolve(roomPath(id), "versions", `${idv}.json`), body);
					const list = readJsonSafe(resolve(roomPath(id), "versions.json"), []);
					list.push({ id: idv, revision, createdAt: Date.now(), author: { id: auth.user, name: auth.full_name || auth.user }, name, bytes: undefined, kind: name ? "named" : "manual" });
					if (list.length > MAX_VERSIONS) list.splice(0, list.length - MAX_VERSIONS);
					atomicWrite(resolve(roomPath(id), "versions.json"), JSON.stringify(list));
					return sendJson(response, 200, { id: idv, revision });
				}
				return sendJson(response, 405, { error: "method not allowed" });
			}

			const identityMatch = /^\/api\/shares\/([^/]+)\/identity$/.exec(path);
			if (identityMatch && request.method === "GET") {
				// Who this cookie is, according to Frappe, for the page that has to
				// join the room. A granted room accepts only the grant's subject, so
				// the client must send this identity in the join; without an endpoint
				// a standalone share tab has nobody to ask and joins as "You".
				//
				// The name expression is `grantFor`'s, so the two cannot drift.
				const id = identityMatch[1];
				const auth = await frappeAuth(cookie, id);
				if (!auth) return sendJson(response, 403, { error: "no access to this file" });
				return sendJson(response, 200, {
					id: auth.user,
					name: auth.full_name || auth.user,
					role: auth.role,
					canEdit: Boolean(auth.can_edit),
				});
			}

			const grantMatch = /^\/rooms\/([^/]+)\/grant$/.exec(path);
			if (grantMatch && request.method === "POST") {
				const id = grantMatch[1];
				const cookie = request.headers.cookie || "";
				// Frappe decides access; the suite signs the short-lived grant.
				const auth = await frappeAuth(cookie, id);
				if (!auth) return sendJson(response, 403, { error: "no access to this file" });
				const token = await issueSuiteGrant(cookie, id, auth.can_edit ? "write" : "read");
				if (!token) return sendJson(response, 403, { error: "no collaboration grant" });
				return sendBuffer(response, 200, Buffer.from(token), { "Content-Type": "text/plain" });
			}

			sendJson(response, 404, { error: "not found" });
		} catch (err) {
			console.error("share error:", redactError(err));
			sendJson(response, 500, { error: "internal error" });
		}
	});

	server.on("upgrade", (request, socket) => {
		handleUpgrade(request, socket).catch(() => socket.destroy());
	});

	server.listen(PORT, () => console.log(`opendoc-share listening on :${PORT}, rooms=${ROOMS}`));
}

function countRooms() {
	const dir = resolve(ROOMS, "rooms");
	if (!existsSync(dir)) return 0;
	return readdirSync(dir).filter((n) => n !== "versions").length;
}
function versionPath(id, versionId) {
	return resolve(roomPath(id), "versions", `${versionId}.json`);
}

// ── Link-edit rooms (Sheets and Slides) ───────────────────────────
//
// The engines behind Sheets and Slides join open rooms by design:
// "anyone with the link may edit while someone is in the room". There is no
// grant and no file binding — the room key IS the credential. These rooms
// are created on demand with a validated key, and joining one asks only for
// a Frappe session (so a link holder must sign in), not for file
// permission: Drive still decides who can open the file, because the bytes
// come from Drive. The room carries edits, never bytes.
const ANON_KEY = /^[A-Za-z0-9-]{8,64}$/;

function anonMarkerPath(roomId) {
	return resolve(roomPath(roomId), "anon");
}

function isAnonRoom(roomId) {
	try {
		return existsSync(anonMarkerPath(roomId));
	} catch {
		return false;
	}
}

function hasSession(cookie) {
	return /(?:^|;\s*)sid=[^;]+/.test(cookie || "");
}

function countAnonRooms() {
	try {
		return readdirSync(resolve(ROOMS, "rooms")).filter((entry) =>
			existsSync(resolve(ROOMS, "rooms", entry, "anon")),
		).length;
	} catch {
		return 0;
	}
}

async function createAnonRoom(roomId) {
	if (!ANON_KEY.test(roomId)) throw new Error("malformed room key");
	const dir = resolve(roomPath(roomId));
	mkdirSync(dir, { recursive: true });
	if (isAnonRoom(roomId)) {
		// Re-creating an existing room is a no-op; callers may retry safely.
		return dir;
	}
	mkdirSync(anonMarkerPath(roomId), { recursive: false, flag: "wx" });
	const journal = journalPath(roomId);
	if (!existsSync(journal)) {
		await new Promise((done, reject) => {
			const created = spawn(RELAY_BIN, ["create", journal], { stdio: ["ignore", "pipe", "pipe"] });
			created.once("exit", (code) => (code === 0 ? done() : reject(new Error(`opendoc-relay create exited with ${code}`))));
			created.once("error", reject);
		});
	}
	if (!existsSync(versionsIndexPath(roomId))) {
		atomicWrite(versionsIndexPath(roomId), JSON.stringify([]));
	}
	return dir;
}
function sendBuffer(response, status, body, headers = {}) {
	response.writeHead(status, { "Cache-Control": "no-store", ...headers });
	response.end(body);
}
function readJsonSafe(path, fallback) {
	try {
		return JSON.parse(readFileSync(path, "utf8"));
	} catch {
		return fallback;
	}
}

async function handleUpgrade(request, socket) {
	const url = new URL(request.url, `http://${request.headers.host || "localhost"}`); // ho-host-allow: URL parse fallback, never a connection target
	// The engines behind Sheets and Slides connect with the room in a query
	// parameter — OpenPresent: /collab?room=<key>, OpenCalc: /collab?doc=<key>.
	// Both are created on the fly from a shared link, so a path match on
	// /rooms/<id> cannot see them; a path match on "/" with a key in the query
	// can. Both kinds of key are validated the same way.
	const pathMatch = /^\/rooms\/([^/]+)$/.exec(url.pathname);
	const queryKey =
		!pathMatch && (url.pathname === "" || url.pathname === "/")
			? url.searchParams.get("room") || url.searchParams.get("doc")
			: null;
	const roomId = pathMatch ? pathMatch[1] : queryKey;
	if (!roomId) return socket.destroy();
	const dir = resolve(roomPath(roomId));
	const cookie = request.headers.cookie || "";
	if (!existsSync(dir)) {
		// A Sheets or Slides link-edit room is minted by the engine at click
		// time: the browser connects to /rooms/<new-key> without having
		// uploaded anything first. Creating it on the fly is the contract —
		// any signed-in visitor may host one, capped so this cannot be used
		// to fill the disk with junk.
		if (!ANON_KEY.test(roomId) || !hasSession(cookie) || countAnonRooms() >= 200) {
			return socket.destroy();
		}
		try {
			console.log(`collab: creating link room ${roomId}`);
			await createAnonRoom(roomId);
		} catch (error) {
			console.error("collab: could not create link room", error);
			return socket.destroy();
		}
	}
	// Suite-issued grant: the tenant is resolved from the signed token, not
	// from a fixed host. Takes precedence over the legacy cookie path.
	const grantToken = url.searchParams.get("grant");
	if (grantToken) {
		try {
			await verifyRoomGrant(grantToken, roomId);
		} catch (error) {
			console.error("collab: grant rejected", error.code || error);
			socket.write("HTTP/1.1 403 Forbidden\r\nConnection: close\r\n\r\n");
			return socket.destroy();
		}
		const relay = await ensureRelay(roomId);
		const head = serializeUpgradeHead(request, roomId);
		const upstream = net.connect(relay.port, "127.0.0.1", () => { // ho-host-allow: loopback to the local relay child
			upstream.write(head);
			socket.pipe(upstream);
			upstream.pipe(socket);
		});
		upstream.on("error", () => socket.destroy());
		socket.on("error", () => upstream.destroy());
		// The grant is short-lived: the client must reconnect with a fresh one
		// before this window ends.
		attachSessionWindow(socket, { windowSeconds: CONFIG.sessionWindowSeconds });
		return;
	}
	if (isAnonRoom(roomId)) {
		// Link rooms: a Frappe session is enough — the key is the credential.
		// Drive permission still governs who can open a file; the room only
		// carries edits while someone is inside it.
		if (!hasSession(cookie)) {
			socket.write("HTTP/1.1 403 Forbidden\r\nConnection: close\r\n\r\n");
			return socket.destroy();
		}
		const relay = await ensureRelay(roomId);
		const head = serializeUpgradeHead(request, roomId);
		const upstream = net.connect(relay.port, "127.0.0.1", () => { // ho-host-allow: loopback to the local relay child
			upstream.write(head);
			socket.pipe(upstream);
			upstream.pipe(socket);
		});
		upstream.on("error", () => socket.destroy());
		socket.on("error", () => upstream.destroy());
		return;
	}
	const auth = await frappeAuth(cookie, roomId);
	if (!auth) {
		socket.write("HTTP/1.1 403 Forbidden\r\nConnection: close\r\n\r\n");
		return socket.destroy();
	}
	const relay = await ensureRelay(roomId);
	const head = serializeUpgradeHead(request, roomId);
	const upstream = net.connect(relay.port, "127.0.0.1", () => { // ho-host-allow: loopback to the local relay child
		upstream.write(head);
		socket.pipe(upstream);
		upstream.pipe(socket);
	});
	upstream.on("error", () => socket.destroy());
	socket.on("error", () => upstream.destroy());
}
function serializeUpgradeHead(request, roomId) {
	const requestLine = `${request.method} /rooms/${roomId}?file=${roomId} HTTP/1.1\r\n`;
	const headers = [
		["Host", request.headers.host || "localhost"], // ho-host-allow: URL parse fallback, never a connection target
		["Connection", "Upgrade"],
		["Upgrade", "websocket"],
		["Sec-WebSocket-Key", request.headers["sec-websocket-key"] || ""],
		["Sec-WebSocket-Version", request.headers["sec-websocket-version"] || "13"],
		["Sec-WebSocket-Protocol", request.headers["sec-websocket-protocol"] || "ODC1"],
		["Origin", request.headers.origin || ""],
	].map(([k, v]) => `${k}: ${v}\r\n`).join("");
	return requestLine + headers + "\r\n";
}
startServer().catch((error) => {
	console.error("share service failed to start:", error);
	process.exit(1);
});
