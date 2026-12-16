import assert from 'node:assert/strict';
import { timingSafeEqual } from 'node:crypto';
import test from 'node:test';

async function setup(t, handler) {
  const { default: worker } = await import(`./worker.js?test=${encodeURIComponent(t.name)}`);
  t.mock.method(globalThis, 'fetch', handler);
  t.mock.method(Math, 'random', () => 0);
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
  return (path = '/api/stocks?limit=2', authorized = true) => {
    const request = new Request('https://stock.example' + path);
    if (authorized) request.headers.set('Authorization', env.ASTOCK_SITE_AUTH);
    return worker.fetch(request, env);
  };
}

test('rotate authenticated reads while preserving queries and origin auth', async (t) => {
  const send = await setup(t, async (url) => new Response(String(url)));
  assert.equal((await send('/api/stocks', false)).status, 401);
  assert.equal(fetch.mock.callCount(), 0);
  for (const region of ['hk', 'sg', 'jp', 'hk']) {
    const result = await send();
    assert.equal(await result.text(), `https://${region}.example/api/stocks?limit=2`);
    const options = fetch.mock.calls.at(-1).arguments[1];
    assert.deepEqual(options.headers, { 'X-Astock-Origin-Key': 'test-key' });
    assert.equal(options.redirect, 'manual');
  }
});

test('skip a throttled provider, keep other providers available, then recover', async (t) => {
  let now = 100000;
  t.mock.method(Date, 'now', () => now);
  const hosts = [];
  const send = await setup(t, async (url) => {
    hosts.push(url.host);
    if (hosts.length === 1) return new Response(null, { status: 429, headers: { 'Retry-After': '30' } });
    return new Response(url.host);
  });
  assert.equal(await (await send()).text(), 'sg.example');
  assert.deepEqual(hosts, ['hk.example', 'sg.example']);
  await send();
  await send();
  assert.equal(await (await send()).text(), 'sg.example');
  await send();
  assert.equal(await (await send('/flow/sh600000')).text(), 'hk.example');
  now += 31000;
  await send();
  await send();
  assert.equal(await (await send()).text(), 'hk.example');
});

test('all regions limited: return the earliest retry and suppress more calls', async (t) => {
  t.mock.method(Date, 'now', () => 100000);
  const send = await setup(t, async (url) => new Response('limited', {
    status: 429, headers: { 'Retry-After': url.host === 'sg.example' ? '15' : '60' },
  }));
  for (let i = 0; i < 2; i++) {
    const result = await send();
    assert.equal(result.status, 429);
    assert.equal(result.headers.get('Retry-After'), '15');
  }
  assert.equal(fetch.mock.callCount(), 3);
});

test('retry transport and gateway failures but stop on a client error', async (t) => {
  const send = await setup(t, async (url) => {
    if (url.host === 'hk.example') throw new Error('reset');
    return new Response(null, { status: url.host === 'sg.example' ? 503 : 404 });
  });
  assert.equal((await send()).status, 404);
  assert.equal(fetch.mock.callCount(), 3);
});
