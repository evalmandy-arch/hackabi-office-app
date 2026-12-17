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

    /**
     * "acme.com" or "https://acme.com/path" -> "https://acme.com".
     *
     * An email address is deliberately NOT accepted: guessing the origin from
     * its domain would let anyone type someone else's address and land on
     * their tenant. The user enters the origin, and it is verified below.
     */
    static String normalize(String input) {
        if (input == null) return null;
        String value = input.trim().toLowerCase();
        if (value.isEmpty() || value.contains("@")) return null;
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

    /** The endpoint that identifies a tenant, over HTTPS only. */
    static String publicConfigUrl(String origin) {
        return origin + "/api/method/ho_tenant.api.public_config";
    }

    /**
     * Whether an origin answered as a Home Office tenant. No redirect is
     * accepted (so a cross-host redirect can never be followed), the status
     * must be 200 and the body must be a tenant public_config.
     */
    static boolean isVerified(int status, String location, String body) {
        if (status != 200) return false; // 3xx included: never follow
        if (location != null && !location.isEmpty()) return false;
        return body != null && body.contains("\"primary_domain\"");
    }

    /** The stored origin (if any), else the packaged one, else null. */
    static String resolve(String stored, String packaged) {
        if (stored != null && !stored.isEmpty()) return stored;
        if (packaged != null && !packaged.isEmpty()) return packaged;
        return null;
    }
}
