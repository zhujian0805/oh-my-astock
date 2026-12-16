const encoder = new TextEncoder();

// Fixed keys keep the cooldown map bounded even for arbitrary request paths.
function provider(path) {
  if (path.startsWith('/api/market/quote/') || path.endsWith('/historical')) return 'tencent';
  if (path.startsWith('/flow/') || path.startsWith('/api/market/flow/') ||
      path === '/api/market/industry-flow') return 'sina';
  if (path === '/api/stocks') return 'catalog';
  if (path.startsWith('/api/stock-flow/')) return 'eastmoney';
  return 'exchange';
}

// Each Worker isolate rotates independently. The API also enforces provider
// cooldowns locally, including for traffic from other Cloudflare locations.
let cursor;
const cooldowns = new Map();

async function proxyMarket(url, env, headers) {
  const origins = [...new Set([
    env.ASTOCK_AZURE_ORIGIN, env.ASTOCK_SINGAPORE_ORIGIN, env.ASTOCK_JAPAN_ORIGIN,
  ].filter(Boolean))];
  cursor ??= Math.floor(Math.random() * origins.length);
  const start = cursor;
  const group = provider(url.pathname);
  const deadline = Date.now() + 27000;
  let retryAt = Infinity;
  let selected = false;
  for (let i = 0; i < origins.length; i++) {
    const index = (start + i) % origins.length;
    const origin = new URL(origins[index]);
    const key = `${origin.origin}:${group}`;
    const until = cooldowns.get(key) || 0;
    if (until > Date.now()) {
      retryAt = Math.min(retryAt, until);
      continue;
    }
    if (!selected) {
      cursor = (index + 1) % origins.length;
      selected = true;
    }
    const remaining = deadline - Date.now();
    if (remaining <= 0) break;
    origin.pathname = url.pathname;
    origin.search = url.search;
    const controller = new AbortController();
    const timer = setTimeout(() => controller.abort(), remaining);
    let response;
    try {
      response = await fetch(origin, {
        headers: { 'X-Astock-Origin-Key': env.ASTOCK_ORIGIN_KEY },
        redirect: 'manual',
        signal: controller.signal,
      });
    } catch {
      continue;
    } finally {
      clearTimeout(timer);
    }
    if (response.status === 429) {
      const seconds = Number(response.headers.get('Retry-After'));
      const delay = Number.isFinite(seconds) && seconds > 0 ? seconds : 60;
      const resume = Math.max(cooldowns.get(key) || 0, Date.now() + delay * 1000);
      cooldowns.set(key, resume);
      retryAt = Math.min(retryAt, resume);
    } else if (![502, 503, 504].includes(response.status)) {
      return response;
    }
    await response.body?.cancel();
  }
  if (Number.isFinite(retryAt)) {
    return Response.json({ error: 'Market provider rate limited' }, {
      status: 429,
      headers: { ...headers, 'Retry-After': String(Math.max(1, Math.ceil((retryAt - Date.now()) / 1000))) },
    });
  }
  return new Response('Market API is unavailable.', { status: 502, headers });
}

export default {
  async fetch(request, env) {
    const headers = { 'Cache-Control': 'private, no-store' };
    if (!env.ASTOCK_SITE_AUTH) {
      return new Response('Site credentials are not configured.', { status: 503, headers });
    }

    const supplied = encoder.encode(request.headers.get('Authorization') ?? '');
    const expected = encoder.encode(env.ASTOCK_SITE_AUTH);
    if (supplied.length !== expected.length || !crypto.subtle.timingSafeEqual(supplied, expected)) {
      return new Response('Sign in to Oh My Astock.', {
        status: 401,
        headers: { ...headers, 'WWW-Authenticate': 'Basic realm="Oh My Astock", charset="UTF-8"' },
      });
    }

    const url = new URL(request.url);
    if (!url.pathname.startsWith('/api/') && !url.pathname.startsWith('/flow/')) {
      const asset = await env.ASSETS.fetch(request);
      const response = new Response(asset.body, asset);
      response.headers.set('Cache-Control', headers['Cache-Control']);
      return response;
    }

    if (request.method !== 'GET') {
      return new Response(null, { status: 405, headers: { ...headers, Allow: 'GET' } });
    }
    if (!env.ASTOCK_AZURE_ORIGIN || !env.ASTOCK_ORIGIN_KEY) {
      return new Response('Market API is not configured.', { status: 503, headers });
    }

    return proxyMarket(url, env, headers);
  },
};
