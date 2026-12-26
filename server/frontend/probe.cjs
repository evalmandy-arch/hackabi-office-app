const { chromium } = require('@playwright/test');

(async () => {
  const browser = await chromium.launch({ channel: 'msedge' });
  const page = await browser.newPage();
  const errors = [];
  const failed = [];
  page.on('console', (m) => { if (m.type() === 'error') errors.push(m.text().slice(0, 160)); });
  page.on('requestfailed', (r) => failed.push(`${r.url().slice(0, 140)} ${r.failure()?.errorText || ''}`));
  page.on('response', (r) => { if (r.status() >= 400) failed.push(`${r.status()} ${r.url().slice(0, 140)}`); });
  try {
    const response = await page.goto('https://desk.hackabi.com/', { timeout: 25000, waitUntil: 'domcontentloaded' });
    console.log('status', response && response.status());
    await page.waitForTimeout(4000);
    console.log('url', page.url());
    console.log('title', await page.title());
    const body = await page.evaluate(() => document.body ? document.body.innerText.slice(0, 200) : '');
    console.log('body', JSON.stringify(body));
    console.log('appChildren', await page.evaluate(() => (document.querySelector('#app') || {}).childElementCount ?? 'no #app'));
  } catch (error) {
    console.log('FAILED', String(error).split('\n')[0].slice(0, 180));
  }
  console.log('console errors:', errors.slice(0, 10));
  console.log('failed/4xx:', failed.slice(0, 10));
  await browser.close();
})();
