import assert from 'node:assert/strict';
import { createHmac } from 'node:crypto';
import test from 'node:test';

const site = 'https://stock.jz.sh.cn';
const sessionKey = 'test-stock-session-key';

async function setup(t, handler) {
  const { default: worker } = await import(`./worker.js?test=${encodeURIComponent(t.name)}`);
  t.mock.method(globalThis, 'fetch', handler);
  t.mock.method(Math, 'random', () => 0);
  const env = {
    ASTOCK_SESSION_KEY: sessionKey,
    ASTOCK_LOGIN_LIMIT: { limit: async () => ({ success: true }) },
    ASSETS: { fetch: async () => new Response('stock dashboard') },
    ASTOCK_ORIGIN_KEY: 'test-key',
    ASTOCK_AZURE_ORIGIN: 'https://hk.example',
    ASTOCK_JAPAN_ORIGIN: 'https://jp.example',
    ASTOCK_SINGAPORE_ORIGIN: 'https://sg.example',
  };
  const send = (path, options, overrides) => worker.fetch(new Request(site + path, options), { ...env, ...overrides });
  return {
    send,
    read: (path = '/api/stocks?limit=2') => {
      const expires = String(Math.floor(Date.now() / 1000) + 3600);
      const signature = createHmac('sha256', sessionKey).update(expires).digest('hex');
      return send(path, { headers: { Cookie: `__Host-astock_session=${expires}.${signature}` } });
    },
  };
}

test('sign in using the main-site password and open the protected page and API', async (t) => {
  const { send } = await setup(t, async (url, options) => {
    if (url instanceof URL) return new Response('market data');
    assert.equal(url, 'https://jz.sh.cn/');
    assert.equal(options.method, 'POST');
    assert.deepEqual(options.headers, { Origin: 'https://jz.sh.cn' });
    assert.equal(options.redirect, 'manual');
    if (options.body.get('password') !== 'main-site-test-password') return new Response(null, { status: 401 });
    return new Response(null, { status: 303, headers: { Location: '/', 'Set-Cookie': '__Host-jz_site=main-site-session' } });
  });
  const path = '/watchlist?view=review';
  const locked = await send(path);
  assert.equal(locked.status, 401);
  assert.match(await locked.text(), /jz\.sh\.cn/);
  assert.equal((await send('/api/stocks')).status, 401);
  assert.equal((await send('/flow/sh600000')).status, 401);
  const login = (password, origin = site, overrides) => send(path, {
    method: 'POST', headers: { Origin: origin }, body: new URLSearchParams({ password }),
  }, overrides);
  assert.equal((await login('main-site-test-password', 'https://elsewhere.example')).status, 403);
  assert.equal((await login('main-site-test-password', site, {
    ASTOCK_LOGIN_LIMIT: { limit: async () => ({ success: false }) },
  })).status, 429);
  assert.equal(fetch.mock.callCount(), 0);
  const wrong = await login('wrong');
  assert.equal(wrong.status, 401);
  assert.equal(wrong.headers.get('Set-Cookie'), null);
  const ok = await login('main-site-test-password');
  assert.equal(ok.status, 303);
  assert.equal(ok.headers.get('Location'), path);
  const cookie = ok.headers.get('Set-Cookie');
  assert.match(cookie, /^__Host-astock_session=\d{10}\.[0-9a-f]{64}; Max-Age=604800; Path=\/; Secure; HttpOnly; SameSite=Lax$/);
  const session = { headers: { Cookie: cookie.split(';')[0] } };
  assert.equal(await (await send(path, session)).text(), 'stock dashboard');
  assert.equal(await (await send('/api/stocks', session)).text(), 'market data');
  assert.equal((await send(path, session, { ASTOCK_SESSION_KEY: 'different' })).status, 401);
  assert.equal((await send(path, session, { ASTOCK_SESSION_KEY: undefined })).status, 503);
  const now = Date.now();
  t.mock.method(Date, 'now', () => now + 8 * 24 * 60 * 60 * 1000);
  assert.equal((await send(path, session)).status, 401);
});

test('fail closed if the main site redirects without issuing a session', async (t) => {
  const { send } = await setup(t, async () => new Response(null, { status: 303, headers: { Location: '/' } }));
  const response = await send('/', {
    method: 'POST', headers: { Origin: site }, body: new URLSearchParams({ password: 'anything' }),
  });
  assert.equal(response.status, 503);
  assert.equal(response.headers.get('Set-Cookie'), null);
});

test('rotate authenticated reads while preserving queries and origin auth', async (t) => {
  const { read: send } = await setup(t, async (url) => new Response(String(url)));
  for (const region of ['hk', 'sg', 'jp', 'hk']) {
    const result = await send();
    assert.equal(await result.text(), `https://${region}.example/api/stocks?limit=2`);
    const options = fetch.mock.calls.at(-1).arguments[1];
    assert.deepEqual(options.headers, { 'X-Astock-Origin-Key': 'test-key' });
    assert.equal(options.redirect, 'manual');
  }
});

test('skip a throttled provider, keep other providers available, then recover', async (t) => {
  let now = Date.now();
  t.mock.method(Date, 'now', () => now);
  const hosts = [];
  const { read: send } = await setup(t, async (url) => {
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
  const now = Date.now();
  t.mock.method(Date, 'now', () => now);
  const { read: send } = await setup(t, async (url) => new Response('limited', {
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
  const { read: send } = await setup(t, async (url) => {
    if (url.host === 'hk.example') throw new Error('reset');
    return new Response(null, { status: url.host === 'sg.example' ? 503 : 404 });
  });
  assert.equal((await send()).status, 404);
  assert.equal(fetch.mock.callCount(), 3);
});
