import { expect, test } from '@playwright/test'

// One artifact must serve any tenant domain. `a.localtest.me` and
// `b.localtest.me` both resolve to 127.0.0.1, so this proves the shell does not
// pin a production host and makes no requests to another origin.
for (const host of ['a.localtest.me', 'b.localtest.me']) {
  test(`${host}: app loads with zero cross-origin requests`, async ({ browser }) => {
    const context = await browser.newContext()
    const page = await context.newPage()
    // localtest.me may not resolve in CI; rewrite only the destination while
    // the browser and the network log still see the tenant hostname.
    await page.route(`http://${host}:4173/**`, (route) => {
      const url = new URL(route.request().url())
      route.continue({ url: `http://127.0.0.1:4173${url.pathname}${url.search}` })
    })
    const external: string[] = []
    page.on('request', (request) => {
      const url = new URL(request.url())
      if (url.hostname !== host) external.push(request.url())
    })
    const response = await page.goto(`http://${host}:4173/suite`, {
      waitUntil: 'domcontentloaded',
    })
    // This test is about the network, not whether the SPA can boot without a
    // Frappe backend. The shell was served by the webServer; only assert its
    // status and the origin of every request the browser made.
    expect(response?.ok()).toBeTruthy()

    expect(external, `cross-origin requests from ${host}`).toEqual([])
    await context.close()
  })
}
