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
    await nav.getByRole('button', { name: '股市数据', exact: true }).click();
    await nav.getByRole('button', { name: '股票市场总貌', exact: true }).click();
    for (const label of [
      '上海证券交易所',
      '深圳证券交易所',
      '地区交易排序',
      '股票行业成交',
      '上海证券交易所-每日概况',
      '证券类别统计',
    ]) {
      await page.locator('aside').getByRole('button', { name: label, exact: true }).click();
      const rows = page.locator('main tbody tr');
      await rows.first().waitFor();
      assert.doesNotMatch(await rows.first().innerText(), /暂无数据/);
      console.log(label, await rows.count());
    }
    await nav.getByRole('button', { name: '股市数据', exact: true }).click();
    await nav.getByRole('button', { name: '历史行情数据', exact: true }).click();
    await page.locator('canvas:visible').first().waitFor();
    await page.locator('tbody tr').first().waitFor();
    await page.getByText('已选股票').click();
    await page.getByPlaceholder('按代码或名称搜索...').fill('平安银行');
    await page.getByRole('button', { name: /000001 平安银行/ }).click();
    await page.getByRole('heading', { name: /000001 历史行情/ }).waitFor();
    await page.locator('canvas:visible').first().waitFor();
    console.log('历史行情数据', await page.locator('tbody tr').count());
    await page.getByText('退出登录').click();
    await page.waitForSelector('#password');
    assert.equal((await api('stocks'))[0], 401);
    console.log('Logged out, API locked');
    assert.ok(counts.every((n) => n > 0));
  } finally {
    await browser.close();
  }
})();
