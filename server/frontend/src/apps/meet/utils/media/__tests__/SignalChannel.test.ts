import { beforeEach, describe, expect, it, vi } from "vitest";

const socket = {
	connected: true,
	disconnect: vi.fn(),
	connect: vi.fn(),
	emit: vi.fn(),
	id: "socket-1",
	io: {
		off: vi.fn(),
		on: vi.fn(),
		opts: {},
	},
	off: vi.fn(),
	on: vi.fn(),
	once: vi.fn((event: string, handler: () => void) => {
		if (event === "connect") handler();
	}),
};

vi.mock("socket.io-client", () => ({
	io: vi.fn(() => socket),
}));

import { io } from "socket.io-client";
import { SocketIOSignalChannel } from "../SignalChannel";

const onceConnectImmediately = (event: string, handler: () => void) => {
	if (event === "connect") handler();
};

describe("SocketIOSignalChannel", () => {
	beforeEach(() => {
		vi.clearAllMocks();
		socket.connected = true;
		socket.connect.mockImplementation(() => socket);
		socket.once.mockImplementation(onceConnectImmediately);
	});

	it("routes Socket.IO Manager reconnect lifecycle events to the manager", async () => {
		const channel = new SocketIOSignalChannel();
		await channel.connect({
			origin: "https://sfu.example.test",
			path: "/socket.io",
			auth: { token: "test" },
		});
		const handler = vi.fn();

		channel.on("reconnect", handler);

		expect(socket.io.on).toHaveBeenCalledWith("reconnect", handler);
		expect(socket.on).not.toHaveBeenCalledWith("reconnect", handler);
	});

	it("removes Manager reconnect listeners from the manager", async () => {
		const channel = new SocketIOSignalChannel();
		await channel.connect({
			origin: "https://sfu.example.test",
			path: "/socket.io",
			auth: { token: "test" },
		});
		const handler = vi.fn();

		channel.off("reconnect_attempt", handler);

		expect(socket.io.off).toHaveBeenCalledWith("reconnect_attempt", handler);
		expect(socket.off).not.toHaveBeenCalledWith("reconnect_attempt", handler);
	});

	it("keeps application signaling events on the namespace socket", async () => {
		const channel = new SocketIOSignalChannel();
		await channel.connect({
			origin: "https://sfu.example.test",
			path: "/socket.io",
			auth: { token: "test" },
		});
		const handler = vi.fn();

		channel.on("producer_created", handler);

		expect(socket.on).toHaveBeenCalledWith("producer_created", handler);
		expect(socket.io.on).not.toHaveBeenCalledWith("producer_created", handler);
	});

	it("registers application listeners supplied before connect", async () => {
		const channel = new SocketIOSignalChannel();
		const handler = vi.fn();
		channel.on("recording:challenge", handler);

		await channel.connect({ origin: "https://sfu.example.test", path: "/socket.io", auth: { token: "test" } });

		expect(socket.on).toHaveBeenCalledWith("recording:challenge", handler);
		expect(socket.on.mock.invocationCallOrder[0]).toBeLessThan(
			socket.connect.mock.invocationCallOrder[0],
		);
	});

	it("starts on polling so a blocked websocket upgrade cannot stall the join", async () => {
		const channel = new SocketIOSignalChannel();
		await channel.connect({
			origin: "https://sfu.example.test",
			path: "/sfu/socket.io",
			auth: { token: "test" },
		});

		expect(vi.mocked(io).mock.calls[0][1]).toMatchObject({
			path: "/sfu/socket.io",
			transports: ["polling", "websocket"],
			timeout: 20000,
		});
	});

	it("reports a transport timeout as a connection problem, not an internal error", async () => {
		socket.once.mockImplementation(() => socket);
		const channel = new SocketIOSignalChannel();
		const connecting = channel.connect({
			origin: "https://sfu.example.test",
			path: "/socket.io",
			auth: { token: "test" },
		});
		const connectError = socket.once.mock.calls.find(
			([event]) => event === "connect_error",
		);
		expect(connectError).toBeDefined();

		(connectError?.[1] as unknown as (error: Error) => void)(new Error("timeout"));

		await expect(connecting).rejects.toThrow("Check your connection");
		expect(socket.disconnect).toHaveBeenCalledTimes(1);
	});
});
