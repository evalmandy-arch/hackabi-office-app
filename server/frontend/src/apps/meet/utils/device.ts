import type { Platform } from "../types";

export function getPlatform(): Platform {
	const ua = navigator.userAgent.toLowerCase();

	if (ua.indexOf("win") > -1) {
		return "win";
	}
	if (ua.indexOf("mac") > -1) {
		return "mac";
	}
	if (ua.indexOf("x11") > -1 || ua.indexOf("linux") > -1) {
		return "linux";
	}

	return "unknown";
}

export function isMobileDevice(): boolean {
	return /android|iphone|ipad|ipod|mobile/i.test(navigator.userAgent);
}

export function canScreenShare(): boolean {
	// Desktop browsers expose getDisplayMedia; newer mobile browsers do too,
	// but some in-app WebViews hide the API while still allowing the browser
	// picker. Keep the button visible on mobile so the feature is discoverable
	// and the start flow can fall back / explain the limitation instead of
	// the button vanishing entirely.
	if (
		typeof navigator !== "undefined" &&
		navigator.mediaDevices &&
		"getDisplayMedia" in navigator.mediaDevices
	) {
		return true;
	}
	return isMobileDevice();
}

export function screenShareUnsupported(): boolean {
	if (typeof navigator === "undefined") return true;
	if (!navigator.mediaDevices) return true;
	return !("getDisplayMedia" in navigator.mediaDevices);
}

// Android WebViews never expose getDisplayMedia (the shell has no screen
// capture pipeline), so screen sharing has to happen in the browser. Detect
// the engine so the guidance names the right fix instead of "try Chrome"
// while the user is already in a browser (or vice versa).
export function isAndroidWebView(): boolean {
	if (typeof navigator === "undefined") return false;
	const ua = navigator.userAgent || "";
	// Android WebViews identify themselves with the legacy "Version/4.0"
	// token (regular Chrome dropped it) or the "wv" token inside the UA.
	return /android/i.test(ua) && (/version\/4\.0/i.test(ua) || /; wv\)/.test(ua));
}

export function screenShareHint(): string {
	if (isAndroidWebView()) {
		return "Screen sharing isn't available inside the app. Open this meeting in your phone's Chrome to share your screen.";
	}
	return "Screen sharing is not available on this device. Try Chrome or Edge on Android, or a desktop.";
}
