import type { Platform } from "../types";

/**
 * Read the injected Capacitor bridge directly. Importing `@/utils/native`
 * here would pull session resources into every Meet media test, and the
 * capability is only ever a synchronous "is the plugin wired?" question.
 */
function hasNativeMeet(): boolean {
	const cap = (
		window as unknown as {
			Capacitor?: {
				isNativePlatform?: () => boolean;
				Plugins?: Record<string, Record<string, unknown>>;
			};
		}
	).Capacitor;
	if (!cap || typeof cap.isNativePlatform !== "function" || !cap.isNativePlatform()) {
		return false;
	}
	const meet = cap.Plugins?.MeetNative;
	return typeof meet?.startScreenShare === "function";
}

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

/** The Android shell supplies screen capture through MediaProjection. */
export function isNativeScreenShareAvailable(): boolean {
	return hasNativeMeet();
}

/** Only the installed shell can enter Android picture-in-picture mode. */
export function canMinimizeMeeting(): boolean {
	return hasNativeMeet();
}

export function canScreenShare(): boolean {
	// The installed Android app has its own capture path when the WebView has
	// no getDisplayMedia; show the same button there as on desktop.
	if (isNativeScreenShareAvailable()) return true;
	// Capability, not platform, decides. Screen capture from a web page or a
	// PWA never ships on Android (Chrome, Firefox, Samsung Internet, WebView),
	// so advertising the button there can only end in a toast nobody can act
	// on. On iPhone it depends on the OS (Safari 27+ supports it), so just
	// check the API directly.
	return (
		typeof navigator !== "undefined" &&
		!!navigator.mediaDevices &&
		"getDisplayMedia" in navigator.mediaDevices
	);
}

/**
 * An in-app WebView (mail/chat link) has the same UA as the installed shell but
 * no bridge, so it can neither share a screen nor keep the call in PiP.
 */
export function needsNativeAppHint(): boolean {
	return isAndroidWebView() && !hasNativeMeet();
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
	if (isNativeScreenShareAvailable()) {
		return "Screen sharing asks for Android's permission, then shares your screen with the meeting.";
	}
	if (isAndroidWebView()) {
		return "Screen sharing isn't possible inside the app. Open this meeting in your phone's browser, or join from a computer.";
	}
	return "Screen sharing isn't possible on this device. Use a computer or an iPhone with iOS 27 or later — or share a document with the other person and work at it together.";
}
