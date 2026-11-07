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
