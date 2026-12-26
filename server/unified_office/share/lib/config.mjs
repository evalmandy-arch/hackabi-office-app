// Per-instance relay configuration (T0.4).
//
// Nothing here is a fixed host or site: the deployment supplies TENANT_ID,
// SITE_URL and SITE_NAME, and FRAPPE_BASE defaults to SITE_URL.
const intOr = (value, fallback) => {
	const parsed = Number(value);
	return Number.isFinite(parsed) && parsed > 0 ? parsed : fallback;
};

export const DEFAULT_GRANT_MAX_LIFETIME_SECONDS = 120;
export const DEFAULT_CLOCK_SKEW_SECONDS = 30;
export const DEFAULT_SESSION_WINDOW_SECONDS = 900;

export function relayConfig(env = process.env) {
	const siteUrl = (env.SITE_URL || "").replace(/\/+$/, "");
	return {
		tenantId: env.TENANT_ID || "",
		siteUrl,
		siteName: env.SITE_NAME || "",
		frappeBase: (env.FRAPPE_BASE || siteUrl).replace(/\/+$/, ""),
		publicBase: (env.PUBLIC_BASE || siteUrl).replace(/\/+$/, ""),
		collabPrefix: env.COLLAB_PREFIX || "/collab",
		storageRoot: env.ROOMS_DIR || "/var/lib/opendoc-rooms",
		grantMaxLifetimeSeconds: intOr(env.GRANT_MAX_LIFETIME_SECONDS, DEFAULT_GRANT_MAX_LIFETIME_SECONDS),
		clockSkewSeconds: intOr(env.GRANT_CLOCK_SKEW_SECONDS, DEFAULT_CLOCK_SKEW_SECONDS),
		sessionWindowSeconds: intOr(env.COLLAB_SESSION_WINDOW_SECONDS, DEFAULT_SESSION_WINDOW_SECONDS),
		keysInline: env.COLLAB_KEYS || "",
		keysFile: env.COLLAB_KEYS_FILE || "",
	};
}

/** Fail fast at startup when the instance is not identified. */
export function requireConfig(config) {
	const missing = ["tenantId", "siteUrl", "siteName"].filter((key) => !config[key]);
	if (missing.length) throw new Error(`relay configuration missing: ${missing.join(", ")}`);
	return config;
}

export function frappeHeaders(config) {
	return { "X-Frappe-Site-Name": config.siteName };
}
