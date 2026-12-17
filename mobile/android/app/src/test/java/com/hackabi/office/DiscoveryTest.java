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
    public void normalizesAWorkEmail() {
        assertEquals("https://acme.com", Discovery.normalize("ada@acme.com"));
        assertEquals("https://sub.acme.co.uk", Discovery.normalize("ada@sub.acme.co.uk"));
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
