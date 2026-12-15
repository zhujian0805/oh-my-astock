const encoder = new TextEncoder();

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

    const origin = new URL(env.ASTOCK_AZURE_ORIGIN);
    origin.pathname = url.pathname;
    origin.search = url.search;
    try {
      return await fetch(origin, {
        headers: { 'X-Astock-Origin-Key': env.ASTOCK_ORIGIN_KEY },
        redirect: 'manual',
      });
    } catch {
      return new Response('Market API is unavailable.', { status: 502, headers });
    }
  },
};
