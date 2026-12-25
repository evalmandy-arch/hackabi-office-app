// Log redaction (T0.4): a grant is a bearer credential, so it must never
// reach a log line, with or without the surrounding URL.
const GRANT_PAIR = /\b(grant=)([^&\s"'<>]+)/gi;

export function redactGrant(value) {
	const text = typeof value === "string" ? value : String(value ?? "");
	return text.replace(GRANT_PAIR, "$1[redacted]");
}

/** Redacts an error's message and stack, keeping the rest readable. */
export function redactError(error) {
	if (!error) return "";
	const text = error.stack || error.message || String(error);
	return redactGrant(text);
}
