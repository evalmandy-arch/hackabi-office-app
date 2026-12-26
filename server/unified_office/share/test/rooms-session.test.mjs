import assert from "node:assert/strict";
import { describe, it } from "node:test";
import { relayConfig, requireConfig } from "../lib/config.mjs";
import { parseRoomId, roomDir, roomId } from "../lib/rooms.mjs";
import { attachSessionWindow, createSessionGuard } from "../lib/session.mjs";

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

	it("rejects hostile tenant ids and document names", () => {
		const root = "/var/lib/opendoc-rooms";
		const hostile = ["..", "../t_b", "t_a/../t_b", "t_a\\..\\t_b", "t_a\u0000", " t_a", "t_a ", "-t_a", "t_".repeat(150)];
		for (const tid of hostile) {
			assert.throws(() => roomDir(root, tid, "Drive File", "f1"), /invalid tenant id/, tid);
		}
		const hostileNames = ["../etc/passwd", "..", "a/b", "a\\b", "a:b", "a\u0000b", "", "x".repeat(300), ".hidden"];
		for (const name of hostileNames) {
			assert.throws(() => roomDir(root, "t_a", "Drive File", name), /invalid name/, name);
		}
		// A colon in a room component would forge the room id structure.
		assert.equal(parseRoomId("t_a:Drive File:a:b"), null);
		// Every accepted path stays under the tenant root.
		const accepted = roomDir(root, "t_a", "Drive File", "f1");
		assert.ok(accepted.startsWith("/var/lib/opendoc-rooms/tenants/t_a/collab/"));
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

	it("keeps a refreshing session past the window and closes a silent one", async () => {
		const fakeClock = () => {
			let now = 0
			let nextId = 1
			const timers = new Map()
			return {
				setTimer: (fn, ms) => {
					const id = nextId++
					timers.set(id, { fn, due: now + ms })
					return id
				},
				clearTimer: (id) => timers.delete(id),
				advance: (ms) => {
					now += ms
					for (const [id, timer] of [...timers]) {
						if (timer.due <= now) {
							timers.delete(id)
							timer.fn()
						}
					}
				},
			}
		}

		// Refreshing before the window survives past the original deadline.
		const clockA = fakeClock()
		const socketA = fakeSocket()
		const refreshing = createSessionGuard(socketA, {
			windowSeconds: 900,
			revalidate: async () => {},
			setTimer: clockA.setTimer,
			clearTimer: clockA.clearTimer,
		})
		clockA.advance(800_000)
		assert.equal(await refreshing.refresh("fresh"), true)
		clockA.advance(200_000) // past the original 900 s window
		assert.equal(socketA.destroyed(), 0, "a refreshing session survives the original window")
		clockA.advance(800_000) // past the refreshed window
		assert.equal(socketA.destroyed(), 1)

		// No refresh: the connection is closed at the window.
		const clockB = fakeClock()
		const socketB = fakeSocket()
		createSessionGuard(socketB, { windowSeconds: 900, revalidate: async () => {}, setTimer: clockB.setTimer, clearTimer: clockB.clearTimer })
		clockB.advance(900_001)
		assert.equal(socketB.destroyed(), 1)

		// Revoked user: the re-presented grant is rejected, so the connection
		// dies at once, inside the window.
		const clockC = fakeClock()
		const socketC = fakeSocket()
		const revoked = createSessionGuard(socketC, {
			windowSeconds: 900,
			revalidate: async () => {
				throw new Error("grant rejected")
			},
			setTimer: clockC.setTimer,
			clearTimer: clockC.clearTimer,
		})
		clockC.advance(100_000)
		assert.equal(await revoked.refresh("stale"), false)
		assert.equal(socketC.destroyed(), 1)
		assert.equal(revoked.closed(), true)
	})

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
