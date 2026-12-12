import { defineConfig } from '@playwright/test'

// T0.3 branding check: the built SPA is served statically and its
// public_config call is proxied to the real bench, so only the site's stored
// configuration changes between the two page loads - never the bundle.
export default defineConfig({
  testDir: './e2e-tenant',
  timeout: 180_000,
  workers: 1,
  use: {},
  webServer: {
    command: 'node ../../scripts/bench/serve-spa-for-e2e.mjs',
    url: 'http://127.0.0.1:4173/', // ho-host-allow: local e2e webServer only
    reuseExistingServer: true,
    timeout: 30_000,
  },
})
