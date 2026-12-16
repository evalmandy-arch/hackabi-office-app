// Session lifetime for relayed connections (T0.4).
//
// A grant is short-lived, so an open connection must present a fresh one
// within the configured window or be closed. The client re-requests a grant
// and reconnects before the window ends.

/**
 * Closes `socket` when the window expires. Returns the timer so callers can
 * test it; `refresh()` starts a new window for a re-presented grant.
 */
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
