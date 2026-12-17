package com.hackabi.office;

import static org.junit.Assert.assertEquals;
import static org.junit.Assert.assertFalse;
import static org.junit.Assert.assertNull;
import static org.junit.Assert.assertTrue;

import org.junit.Test;

/** Discovery normalization (T0.6): pure Java, no Android SDK needed. */
public class DiscoveryTest {
    @Test
    public void normalizesADomain() {
        assertEquals("https://acme.com", Discovery.normalize("acme.com"));
        assertEquals("https://acme.com", Discovery.normalize("  ACME.com "));
        assertEquals("https://acme.com", Discovery.normalize("https://acme.com/desk?x=1"));
        assertEquals("https://acme.com:8443", Discovery.normalize("https://acme.com:8443/path"));
    }

    @Test
    public void neverGuessesAnOriginFromAnEmail() {
        assertNull(Discovery.normalize("ada@acme.com"));
        assertNull(Discovery.normalize("ada@sub.acme.co.uk"));
    }

    @Test
    public void verifiesThroughPublicConfigWithoutFollowingRedirects() {
        assertEquals("https://acme.com/api/method/ho_tenant.api.public_config", Discovery.publicConfigUrl("https://acme.com"));
        String body = "{\"message\":{\"primary_domain\":\"acme.com\"}}";
        assertTrue(Discovery.isVerified(200, null, body));
        // A redirect is never followed, even to the same host.
        assertFalse(Discovery.isVerified(302, "https://acme.com/elsewhere", body));
        // A cross-host redirect would be the takeover path.
        assertFalse(Discovery.isVerified(302, "https://evil.example/", body));
        assertFalse(Discovery.isVerified(200, null, "<html>not a tenant</html>"));
        assertFalse(Discovery.isVerified(500, null, body));
    }

    @Test
    public void rejectsAnythingThatIsNotAPublicHttpsDomain() {
        assertNull(Discovery.normalize(""));
        assertNull(Discovery.normalize(null));
        assertNull(Discovery.normalize("http://acme.com"));
        assertNull(Discovery.normalize("https://127.0.0.1"));
        assertNull(Discovery.normalize("https://localhost"));
        assertNull(Discovery.normalize("https://-bad.acme.com"));
        assertNull(Discovery.normalize("https://acme..com"));
    }

    @Test
    public void storedOriginWinsOverThePackagedOne() {
        assertEquals("https://a.com", Discovery.resolve("https://a.com", "https://b.com"));
        assertEquals("https://b.com", Discovery.resolve("", "https://b.com"));
        assertEquals("https://b.com", Discovery.resolve(null, "https://b.com"));
        assertNull(Discovery.resolve(null, null));
    }

    @Test
    public void domainChecks() {
        assertTrue(Discovery.isDomain("acme.com"));
        assertFalse(Discovery.isDomain("acme"));
        assertFalse(Discovery.isDomain("10.0.0.1"));
        assertFalse(Discovery.isDomain("a_b.com"));
    }
}
