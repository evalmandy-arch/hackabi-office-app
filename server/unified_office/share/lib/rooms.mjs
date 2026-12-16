// Tenant-scoped room identity and storage (T0.4).
//
// A room is `<tid>:<doctype>:<name>`; snapshots and revisions live under
// `tenants/<tid>/collab/`. Components are validated so a name can never escape
// its tenant directory.
import { resolve } from "node:path";

// Doctype names contain spaces ("Drive File"), so spaces are allowed; path
// separators and traversal are not.
const COMPONENT = /^[A-Za-z0-9][A-Za-z0-9 ._-]{0,199}$/;

export function assertComponent(label, value) {
	if (
		typeof value !== "string" ||
		!COMPONENT.test(value) ||
		value !== value.trim() ||
		value.includes("..") ||
		value.includes("/") ||
		value.includes("\\")
	) {
		throw new Error(`invalid ${label}: ${value}`);
	}
	return value;
}

export function roomId(tid, doctype, name) {
	return `${assertComponent("tenant id", tid)}:${assertComponent("doctype", doctype)}:${assertComponent("name", name)}`;
}

/** Parses a room id back into its parts; null when malformed. */
export function parseRoomId(id) {
	const parts = typeof id === "string" ? id.split(":") : [];
	if (parts.length !== 3) return null;
	try {
		const [tid, doctype, name] = parts.map((part, index) =>
			assertComponent(["tenant id", "doctype", "name"][index], part),
		);
		return { tid, doctype, name };
	} catch {
		return null;
	}
}

export function tenantCollabRoot(storageRoot, tid) {
	return resolve(storageRoot, "tenants", assertComponent("tenant id", tid), "collab");
}

export function roomDir(storageRoot, tid, doctype, name) {
	return resolve(tenantCollabRoot(storageRoot, tid), assertComponent("doctype", doctype), assertComponent("name", name));
}
