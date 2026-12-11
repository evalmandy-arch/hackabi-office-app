import { defineConfig } from '@playwright/test'

export default defineConfig({
  testDir: './e2e',
  timeout: 60_000,
  use: { baseURL: 'http://a.localtest.me:4173' },
  webServer: {
    command: 'node ../../scripts/bench/serve-spa-for-e2e.mjs',
    url: 'http://a.localtest.me:4173/',
    reuseExistingServer: true,
    timeout: 30_000,
  },
})
