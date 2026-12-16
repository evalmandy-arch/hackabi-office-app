import assert from "node:assert/strict";
import { describe, it } from "node:test";
import { relayConfig, requireConfig } from "../lib/config.mjs";
import { parseRoomId, roomDir, roomId } from "../lib/rooms.mjs";
import { attachSessionWindow } from "../lib/session.mjs";

describe("relay config", () => {
	it("uses per-instance values and defaults FRAPPE_BASE to the site URL", () => {
		const config = relayConfig({
			TENANT_ID: "t_tenant_a",
			SITE_URL: "https://a.localtest.me/",
			SITE_NAME: "a.example",
		});
		assert.equal(config.tenantId, "t_tenant_a");
		assert.equal(config.siteUrl, "https://a.localtest.me");
		assert.equal(config.frappeBase, "https://a.localtest.me");
		assert.equal(config.grantMaxLifetimeSeconds, 120);
		assert.equal(config.sessionWindowSeconds, 900);
	});

	it("has no fixed host fallback", () => {
		const config = relayConfig({});
		assert.equal(config.frappeBase, "");
		assert.throws(() => requireConfig(config), /tenantId, siteUrl, siteName/);
	});
});

describe("tenant rooms", () => {
	it("names rooms by tenant, doctype and name", () => {
		assert.equal(roomId("t_a", "Drive File", "f1"), "t_a:Drive File:f1");
		assert.deepEqual(parseRoomId("t_a:Drive File:f1"), { tid: "t_a", doctype: "Drive File", name: "f1" });
		assert.equal(parseRoomId("t_a:f1"), null);
	});

	it("stores each tenant under its own directory and refuses escapes", () => {
		const root = "/var/lib/opendoc-rooms";
		assert.equal(roomDir(root, "t_a", "Drive File", "f1"), "/var/lib/opendoc-rooms/tenants/t_a/collab/Drive File/f1");
		assert.throws(() => roomDir(root, "../t_b", "Drive File", "f1"), /invalid tenant id/);
		assert.throws(() => roomDir(root, "t_a", "Drive File", "../../etc"), /invalid name/);
	});
});

describe("session window", () => {
	const fakeSocket = () => {
		const listeners = {};
		let destroyed = 0;
		return {
			once: (event, handler) => (listeners[event] = handler),
			destroy: () => destroyed++,
			close: () => listeners.close?.(),
			destroyed: () => destroyed,
		};
	};

	it("closes a connection that presented no fresh grant in the window", () => {
		const socket = fakeSocket();
		let scheduled;
		let cleared = 0;
		attachSessionWindow(socket, {
			windowSeconds: 900,
			setTimer: (fn, ms) => {
				scheduled = { fn, ms };
				return 1;
			},
			clearTimer: () => cleared++,
		});
		assert.equal(scheduled.ms, 900_000);
		scheduled.fn();
		assert.equal(socket.destroyed(), 1);
		socket.close();
		assert.equal(cleared, 1);
	});

	it("re-arms the window when a fresh grant is presented", () => {
		const socket = fakeSocket();
		const timers = [];
		const session = attachSessionWindow(socket, {
			windowSeconds: 60,
			setTimer: (fn, ms) => {
				timers.push({ fn, ms });
				return timers.length;
			},
			clearTimer: () => {},
		});
		session.refresh();
		assert.equal(timers.length, 2);
		assert.equal(timers[1].ms, 60_000);
	});
});
