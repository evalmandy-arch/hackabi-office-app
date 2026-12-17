package com.hackabi.office;

/**
 * Resolves which site the shell talks to (T0.6).
 *
 * The packaged config is only a default: the discovery screen lets the user
 * point this install at their company's domain, so one build serves several
 * tenants and a tenant's domain change needs no app rebuild. The stored origin
 * wins; nothing tenant-specific is compiled in.
 */
final class Discovery {
    private Discovery() {}

    /** "acme.com", "https://acme.com/path" or "ada@acme.com" -> "https://acme.com". */
    static String normalize(String input) {
        if (input == null) return null;
        String value = input.trim().toLowerCase();
        if (value.isEmpty()) return null;
        int at = value.lastIndexOf('@');
        if (at >= 0) value = value.substring(at + 1);
        if (!value.contains("://")) value = "https://" + value;
        try {
            java.net.URI uri = new java.net.URI(value);
            String scheme = uri.getScheme();
            String host = uri.getHost();
            if (scheme == null || !scheme.equals("https") || host == null) return null;
            if (!isDomain(host)) return null;
            int port = uri.getPort();
            return "https://" + host + (port > 0 ? ":" + port : "");
        } catch (Exception e) {
            return null;
        }
    }

    /** A public DNS name: dot-separated labels, never an IP literal. */
    static boolean isDomain(String host) {
        if (host == null || host.length() > 253 || !host.contains(".")) return false;
        if (host.matches("^[0-9.]+$")) return false;
        for (String label : host.split("\\.")) {
            if (label.isEmpty() || label.length() > 63) return false;
            if (!label.matches("[a-z0-9]([a-z0-9-]*[a-z0-9])?")) return false;
        }
        return true;
    }

    /** The stored origin (if any), else the packaged one, else null. */
    static String resolve(String stored, String packaged) {
        if (stored != null && !stored.isEmpty()) return stored;
        if (packaged != null && !packaged.isEmpty()) return packaged;
        return null;
    }
}
