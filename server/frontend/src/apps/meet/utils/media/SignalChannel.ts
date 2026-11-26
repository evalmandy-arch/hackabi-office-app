/**
 * SignalChannel
 * Transport seam between SFU domain logic and raw socket implementation.
 * One adapter = hypothetical seam. Two adapters = real seam.
 */

import { io, type Socket } from "socket.io-client";

// Polling first is deliberate: engine.io only opens `transports[0]` unless
// `tryAllTransports` is set, so a websocket-first list is websocket-only. On
// mobile data the HTTPS handshake works while a WSS upgrade can stall, which
// used to end in "SignalChannel connection timeout". Polling establishes the
// session over ordinary HTTPS and socket.io then upgrades it opportunistically.
const DEFAULT_TRANSPORTS = ["polling", "websocket"];
const DEFAULT_TIMEOUT_MS = 20000;
const BACKSTOP_GRACE_MS = 5000;
const REACHABILITY_ERROR =
	"Couldn't reach the meeting server. Check your connection and try again.";

/** Translate transport failures for the user, but keep auth/protocol errors as-is. */
function connectionFailure(error: unknown): Error {
	const raw = error instanceof Error ? error.message : String(error ?? "");
	if (!/timeout|websocket error|poll error|transport error|network/i.test(raw)) {
		return error instanceof Error ? error : new Error(raw || REACHABILITY_ERROR);
	}
	console.warn("[SignalChannel] transport failure:", error);
	return new Error(REACHABILITY_ERROR);
}

interface SignalChannelConfig {
	origin: string;
	path: string;
	auth: { token: string };
	reconnection?: boolean;
	reconnectionAttempts?: number;
	reconnectionDelay?: number;
	reconnectionDelayMax?: number;
	transports?: string[];
	timeout?: number;
}

export interface SignalChannel {
	connect(config: SignalChannelConfig): Promise<void>;
	disconnect(): void;
	emit(
		event: string,
		data: unknown,
		callback?: (response: unknown) => void,
	): void;
	on(event: string, handler: (...args: unknown[]) => void): void;
	off(event: string, handler?: (...args: unknown[]) => void): void;
	isConnected(): boolean;
	id(): string | null;
	updateAuth(token: string): void;
}

export class SocketIOSignalChannel implements SignalChannel {
	private socket: Socket | null = null;
	private pendingListeners = new Map<string, Set<(...args: unknown[]) => void>>();
	private static readonly MANAGER_EVENTS = new Set([
		"reconnect_attempt",
		"reconnect_error",
		"reconnect_failed",
		"reconnect",
	]);

	async connect(config: SignalChannelConfig): Promise<void> {
		const timeout = config.timeout ?? DEFAULT_TIMEOUT_MS;
		this.socket = io(config.origin, {
			path: config.path,
			auth: config.auth,
			reconnection:
				config.reconnection === undefined ? true : config.reconnection,
			reconnectionAttempts:
				config.reconnectionAttempts === undefined
					? 5
					: config.reconnectionAttempts,
			reconnectionDelay:
				config.reconnectionDelay === undefined
					? 1000
					: config.reconnectionDelay,
			reconnectionDelayMax:
				config.reconnectionDelayMax === undefined
					? 5000
					: config.reconnectionDelayMax,
			upgrade: true,
			transports: config.transports ?? DEFAULT_TRANSPORTS,
			timeout,
			forceNew: true,
			withCredentials: false,
			autoConnect: false,
		});
		for (const [event, handlers] of this.pendingListeners) {
			for (const handler of handlers) this.addListener(event, handler);
		}

		return new Promise<void>((resolve, reject) => {
			let settled = false;
			let backstop: ReturnType<typeof setTimeout> | null = null;
			const detach = () => {
				if (backstop) clearTimeout(backstop);
				backstop = null;
				this.socket?.off("connect", onConnect);
				this.socket?.off("connect_error", onConnectError);
			};
			const onConnect = () => {
				if (settled) return;
				settled = true;
				detach();
				resolve();
			};
			const onConnectError = (error: Error) => {
				if (settled) return;
				settled = true;
				detach();
				this.disconnect();
				reject(connectionFailure(error));
			};
			this.socket?.once("connect", onConnect);
			this.socket?.once("connect_error", onConnectError);
			this.socket?.connect();

			// Backstop, not the primary timeout: socket.io's own `timeout` fires
			// first. Give it a little grace so a slow connection isn't cut off
			// while the handshake is still in flight.
			if (!settled) {
				backstop = setTimeout(() => {
					if (settled) return;
					settled = true;
					detach();
					this.disconnect();
					reject(new Error(REACHABILITY_ERROR));
				}, timeout + BACKSTOP_GRACE_MS);
			}
		});
	}

	disconnect(): void {
		if (this.socket) {
			this.socket.disconnect();
			this.socket = null;
		}
	}

	emit(
		event: string,
		data: unknown,
		callback?: (response: unknown) => void,
	): void {
		if (!this.socket) {
			throw new Error("SignalChannel not connected");
		}
		if (callback) {
			this.socket.emit(event, data, callback);
		} else {
			this.socket.emit(event, data);
		}
	}

	on(event: string, handler: (...args: unknown[]) => void): void {
		if (!this.socket) {
			const handlers = this.pendingListeners.get(event) ?? new Set();
			handlers.add(handler);
			this.pendingListeners.set(event, handlers);
			return;
		}
		this.addListener(event, handler);
	}

	private addListener(event: string, handler: (...args: unknown[]) => void): void {
		if (!this.socket) return;
		if (SocketIOSignalChannel.MANAGER_EVENTS.has(event)) {
			this.socket.io.on(event, handler);
			return;
		}
		this.socket.on(event, handler);
	}

	off(event: string, handler?: (...args: unknown[]) => void): void {
		const pending = this.pendingListeners.get(event);
		if (handler) pending?.delete(handler);
		else this.pendingListeners.delete(event);
		if (pending?.size === 0) this.pendingListeners.delete(event);
		if (!this.socket) return;
		if (SocketIOSignalChannel.MANAGER_EVENTS.has(event)) {
			if (handler) {
				this.socket.io.off(event, handler);
			} else {
				this.socket.io.off(event);
			}
			return;
		}
		if (handler) {
			this.socket.off(event, handler);
		} else {
			this.socket.off(event);
		}
	}

	isConnected(): boolean {
		return this.socket?.connected || false;
	}

	id(): string | null {
		return this.socket?.id || null;
	}

	updateAuth(token: string): void {
		if (!this.socket) return;
		this.socket.auth = { token };
		const managerOptions = this.socket.io.opts as typeof this.socket.io.opts & {
			auth?: { token?: string };
		};
		managerOptions.auth = { token };
	}
}
