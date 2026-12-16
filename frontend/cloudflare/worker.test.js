import assert from 'node:assert/strict';
import { timingSafeEqual } from 'node:crypto';
import test from 'node:test';
import worker from './worker.js';

test('route authenticated market requests by Cloudflare country only', async (t) => {
  t.mock.method(globalThis, 'fetch', async (url) => new Response(String(url)));
  // Workers exposes this Node primitive on Web Crypto.
  Object.defineProperty(crypto.subtle, 'timingSafeEqual', { value: timingSafeEqual, configurable: true });
  t.after(() => { delete crypto.subtle.timingSafeEqual; });
  const env = {
    ASTOCK_SITE_AUTH: 'Basic test',
    ASTOCK_ORIGIN_KEY: 'test-key',
    ASTOCK_AZURE_ORIGIN: 'https://hk.example',
    ASTOCK_JAPAN_ORIGIN: 'https://jp.example',
    ASTOCK_SINGAPORE_ORIGIN: 'https://sg.example',
  };
  const path = '/api/stocks?limit=2';
  const request = new Request('https://stock.example' + path, { headers: { 'CF-IPCountry': 'JP' } });
  assert.equal((await worker.fetch(request, env)).status, 401);
  assert.equal(fetch.mock.callCount(), 0);
  request.headers.set('Authorization', env.ASTOCK_SITE_AUTH);
  for (const [country, region] of [['CN', 'hk'], ['SG', 'sg'], ['JP', 'jp'], [null, 'hk']]) {
    request.cf = country ? { country } : undefined;
    const result = await worker.fetch(request, env);
    assert.equal(await result.text(), `https://${region}.example${path}`);
    const options = fetch.mock.calls.at(-1).arguments[1];
    assert.deepEqual(options.headers, { 'X-Astock-Origin-Key': env.ASTOCK_ORIGIN_KEY });
    assert.equal(options.redirect, 'manual');
  }
});
