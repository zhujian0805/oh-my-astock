const { chromium } = require('playwright');
const assert = require('node:assert/strict');
const password = require('node:fs').readFileSync(0, 'utf8').trim();
(async () => {
  const browser = await chromium.launch({ channel: 'chrome' });
  try {
    const page = await browser.newPage({ baseURL: process.argv[2] });
    page.setDefaultTimeout(15000);
    await page.goto('/');
    const api = (path) =>
      page.evaluate(async (path) => {
        const res = await fetch(`/api/${path}`);
        return [res.status, res.ok ? (await res.json()).data.length : 0];
      }, path);
    assert.equal((await api('stocks'))[0], 401);
    await page.fill('#password', password);
    await page.click('button');
    const nav = page.getByRole('navigation', { name: '主导航' });
    console.log('Authenticated:', await nav.innerText());
    const paths = [
      'stocks',
      'stocks/600519/historical?start_date=2025-01-01&end_date=2025-02-28',
      ...[
        'sse-summary',
        'szse-summary',
        'szse-area-summary',
        'szse-sector-summary',
        'sse-daily-deals',
        'security-categories',
      ].map((x) => 'market/' + x),
    ];
    const counts = await Promise.all(
      paths.map(async (path) => {
        const [status, count] = await api(path);
        console.log(path, status, count);
        return count;
      })
    );
    for (const [label, selector] of [
      ['个股综合研判', '.st-meter'],
      ['自选对比', 'tbody tr'],
      ['价值选股', 'tbody tr'],
    ]) {
      await nav.getByText(label).click();
      await page.waitForSelector(selector);
      console.log(label, await page.locator(selector).count());
    }
    await page.getByText('退出登录').click();
    await page.waitForSelector('#password');
    assert.equal((await api('stocks'))[0], 401);
    console.log('Logged out, API locked');
    assert.ok(counts.every((n) => n > 0));
  } finally {
    await browser.close();
  }
})();
