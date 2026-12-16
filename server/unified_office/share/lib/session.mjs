// Session lifetime for relayed connections (T0.4).
//
// A grant is short-lived, so an open connection must present a fresh one
// within the configured window or be closed. The client re-requests a grant
// and reconnects before the window ends.

/**
 * Closes `socket` when the window expires. Returns the timer so callers can
 * test it; `refresh()` starts a new window for a re-presented grant.
 */
/**
 * A window that can be refreshed by re-presenting a grant. `revalidate` gets
 * the new token: if it rejects (revoked user, expired or replayed grant), the
 * connection is closed immediately; if it resolves, the window re-arms.
 */
export function createSessionGuard(socket, options) {
	const { windowSeconds, revalidate, setTimer = setTimeout, clearTimer = clearTimeout } = options;
	let closed = false;
	const close = () => {
		if (closed) return;
		closed = true;
		socket.destroy();
	};
	let window;
	const arm = () => {
		if (window) clearTimer(window);
		window = setTimer(close, windowSeconds * 1000);
		window?.unref?.();
	};
	arm();
	socket.once?.("close", () => window && clearTimer(window));
	return {
		async refresh(token) {
			try {
				await revalidate(token);
			} catch {
				close();
				return false;
			}
			arm();
			return true;
		},
		closed: () => closed,
	};
}

export function attachSessionWindow(socket, options) {
	const {
		windowSeconds,
		setTimer = setTimeout,
		clearTimer = clearTimeout,
		onExpire = () => socket.destroy(),
	} = options;
	let timer;
	const arm = () => {
		if (timer) clearTimer(timer);
		timer = setTimer(onExpire, windowSeconds * 1000);
		timer?.unref?.();
	};
	arm();
	socket.once?.("close", () => timer && clearTimer(timer));
	return { refresh: arm, timer: () => timer };
}
