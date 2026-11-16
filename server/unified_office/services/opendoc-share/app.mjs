#!/usr/bin/env node
// Collaboration service for the OpenDoc engine on office.hackabi.com.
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
import { createReadStream, mkdirSync, readFileSync, writeFileSync, existsSync, rmSync, readdirSync, readFileSync as readFileSyncOnce } from "node:fs";
import http from "node:http";
import net from "node:net";
import { resolve } from "node:path";

const ROOMS = process.env.ROOMS_DIR || "/var/lib/opendoc-rooms";
const PORT = Number(process.env.PORT || 8100);
const FRAPPE_BASE = process.env.FRAPPE_BASE || "http://backend:8000";
const PUBLIC_BASE = process.env.PUBLIC_BASE || "https://office.hackabi.com";
const COLLAB_PREFIX = process.env.COLLAB_PREFIX || "/collab";
const RELAY_BIN = process.env.RELAY_BIN || "/usr/local/bin/opendoc-relay";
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
		writeFileSync(PRIVATE_KEY_PATH, pair.privateKey.export({ format: "der", type: "pkcs8" }));
		writeFileSync(PUBLIC_KEY_PATH, pair.publicKey.export({ format: "der", type: "spki" }));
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
	const response = await fetch(`${FRAPPE_BASE}/api/method/${path}`, {
		...init,
		headers: {
			Cookie: cookie,
			"X-Frappe-Site-Name": "office.hackabi.com",
			...(init.headers || {}),
		},
	});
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
const relayChildren = new Map();

async function ensureRelay(roomId) {
	const existing = relayChildren.get(roomId);
	if (existing) return existing;
	const bin = RELAY_BIN;
	if (!existsSync(bin)) throw new Error("relay binary missing at " + RELAY_BIN);
	const port = await getFreePort();
	const child = spawn(bin, ["serve", journalPath(roomId), `127.0.0.1:${port}`, "granted", publicKeyB64Url, `${PUBLIC_BASE}${COLLAB_PREFIX}/rooms/${roomId}`], {
		stdio: ["ignore", "pipe", "pipe"],
	});
	child.stdout.on("data", (data) => process.stdout.write(`relay[${roomId}] ${data}`));
	child.stderr.on("data", (data) => process.stderr.write(`relay[${roomId}] ${data}`));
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
		listener.listen(0, "127.0.0.1", () => {
			const port = listener.address().port;
			listener.close(() => done(port));
		});
	});
}

function roomForFile(fileId) {
	// mkdir acts as the room-existence marker.
	const dir = resolve(ROOMS, "rooms", fileId);
	if (!existsSync(dir)) return null;
	return dir;
}

async function createRoom(fileId, seed) {
	const dir = resolve(ROOMS, "rooms", fileId);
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
	writeFileSync(seedPath, seed);
	writeFileSync(snapshotPath, seed);
	writeFileSync(resolve(dir, "versions.json"), JSON.stringify([]));
	return dir;
}

function readRoomState(roomId) {
	const dir = resolve(ROOMS, "rooms", roomId);
	if (!existsSync(dir)) return null;
	return dir;
}

function readSnapshot(roomId) {
	const path = resolve(ROOMS, "rooms", roomId, "snapshot.json");
	if (!existsSync(path)) return null;
	const raw = readFileSync(path);
	return raw;
}
async function snapshotRevision(roomId) {
	// Monotonic revision counter on disk; bump happens on publish.
	const path = resolve(ROOMS, "rooms", roomId, "snapshot.revision");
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
			const url = new URL(request.url, `http://${request.headers.host || "localhost"}`);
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
					response.writeHead(200, { "Content-Type": "application/json", "Cache-Control": "no-store", "X-Document-Revision": String(await snapshotRevision(id)) });
					return response.end(snapshot);
				}
				if (request.method === "POST" && auth.role === "editor") {
					const body = await bytes(request);
					const parsed = JSON.parse(body.toString("utf8"));
					if (parsed?.collabSnapshotVersion !== 1) throw new Error("malformed collab snapshot");
					writeFileSync(resolve(ROOMS, "rooms", id, "snapshot.json"), body);
					try {
						const current = Number(readFileSync(resolve(ROOMS, "rooms", id, "snapshot.revision"), "utf8").trim());
						const next = (Number.isFinite(current) ? current : 0) + 1;
						writeFileSync(resolve(ROOMS, "rooms", id, "snapshot.revision"), String(next));
					} catch {
						writeFileSync(resolve(ROOMS, "rooms", id, "snapshot.revision"), "1");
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
					const list = readJsonSafe(resolve(ROOMS, "rooms", id, "versions.json"), []);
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
					mkdirSync(resolve(ROOMS, "rooms", id, "versions"), { recursive: true });
					writeFileSync(resolve(ROOMS, "rooms", id, "versions", `${idv}.json`), body);
					const list = readJsonSafe(resolve(ROOMS, "rooms", id, "versions.json"), []);
					list.push({ id: idv, revision, createdAt: Date.now(), author: { id: auth.user, name: auth.full_name || auth.user }, name, bytes: undefined, kind: name ? "named" : "manual" });
					if (list.length > MAX_VERSIONS) list.splice(0, list.length - MAX_VERSIONS);
					writeFileSync(resolve(ROOMS, "rooms", id, "versions.json"), JSON.stringify(list));
					return sendJson(response, 200, { id: idv, revision });
				}
				return sendJson(response, 405, { error: "method not allowed" });
			}

			const grantMatch = /^\/rooms\/([^/]+)\/grant$/.exec(path);
			if (grantMatch && request.method === "POST") {
				const id = grantMatch[1];
				const cookie = request.headers.cookie || "";
				// Frappe's permission answer -> `grantFor` with sub/name/role/audience.
				const auth = await frappeAuth(cookie, id);
				if (!auth) return sendJson(response, 403, { error: "no access to this file" });
				const token = grantFor(id, auth, auth.role);
				return sendBuffer(response, 200, Buffer.from(token), { "Content-Type": "text/plain" });
			}

			sendJson(response, 404, { error: "not found" });
		} catch (err) {
			console.error("share error:", err);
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
	return resolve(ROOMS, "rooms", id, "versions", `${versionId}.json`);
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
	const url = new URL(request.url, `http://${request.headers.host || "localhost"}`);
	const match = /^\/rooms\/([^/]+)$/.exec(url.pathname);
	if (!match) return socket.destroy();
	const roomId = match[1];
	const dir = resolve(ROOMS, "rooms", roomId);
	if (!existsSync(dir)) return socket.destroy();
	const cookie = request.headers.cookie || "";
	const auth = await frappeAuth(cookie, roomId);
	if (!auth) {
		socket.write("HTTP/1.1 403 Forbidden\r\nConnection: close\r\n\r\n");
		return socket.destroy();
	}
	const relay = await ensureRelay(roomId);
	const head = serializeUpgradeHead(request, roomId);
	const upstream = net.connect(relay.port, "127.0.0.1", () => {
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
		["Host", request.headers.host || "localhost"],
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
