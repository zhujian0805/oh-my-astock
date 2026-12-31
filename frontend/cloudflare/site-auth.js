const site = 'https://jz.sh.cn';
const cookieName = '__Host-astock_session';
const lifetime = 7 * 24 * 60 * 60;
const encoder = new TextEncoder();
const headers = {
  'Cache-Control': 'private, no-store',
  'X-Robots-Tag': 'noindex, nofollow',
};

function prompt(request, failed = false) {
  const body = `<!doctype html>
<html lang="zh-CN">
<meta charset="utf-8">
<meta name="viewport" content="width=device-width, initial-scale=1">
<title>访问验证 · Oh My Astock</title>
<style>
  :root { color-scheme: light dark; font: 100%/1.5 system-ui, sans-serif; }
  main { max-width: 28rem; margin: 10vh auto; padding: 1.25rem; }
  label, input, button { display: block; }
  input, button { font: inherit; min-height: 44px; margin-block: .5rem 1rem; }
  input { box-sizing: border-box; width: 100%; }
</style>
<main>
  <h1>访问验证</h1>
  <p>请输入 jz.sh.cn 主站的访问密码。</p>
  <form method="post">
    <label for="password">访问密码</label>
    <input id="password" name="password" type="password" autocomplete="current-password" maxlength="256" required${failed ? ' aria-invalid="true" aria-describedby="login-error"' : ''}>
    ${failed ? '<p id="login-error">密码不正确，请再试一次。</p>' : ''}
    <button type="submit">进入股票页面</button>
  </form>
</main>`;
  return new Response(request.method === 'HEAD' ? null : body, {
    status: 401,
    headers: {
      ...headers,
      'Content-Type': 'text/html; charset=utf-8',
      'Content-Security-Policy': "default-src 'none'; style-src 'unsafe-inline'; form-action 'self'; base-uri 'none'; frame-ancestors 'none'",
      'X-Content-Type-Options': 'nosniff',
    },
  });
}

async function validSession(request, key) {
  const cookie = request.headers.get('Cookie')?.split(';').map(value => value.trim())
    .find(value => value.startsWith(`${cookieName}=`));
  const match = cookie?.slice(cookieName.length + 1).match(/^(\d{10})\.([0-9a-f]{64})$/);
  if (!match || Number(match[1]) <= Math.floor(Date.now() / 1000)) return false;
  const [, expires, signature] = match;
  const bytes = Uint8Array.from(signature.match(/../g), byte => parseInt(byte, 16));
  return crypto.subtle.verify('HMAC', key, bytes, encoder.encode(expires));
}

async function signIn(request, env, url, key) {
  if (request.headers.get('Origin') !== url.origin) {
    return new Response(null, { status: 403, headers });
  }
  if (request.headers.get('Content-Type')?.split(';')[0] !== 'application/x-www-form-urlencoded') {
    return new Response(null, { status: 415, headers });
  }
  const { success } = await env.ASTOCK_LOGIN_LIMIT.limit({ key: request.headers.get('CF-Connecting-IP') || 'unknown' });
  if (!success) return new Response('Too many sign-in attempts.', { status: 429, headers });

  const entered = new URLSearchParams(await request.text()).get('password');
  if (!entered || entered.length > 256) return prompt(request, true);

  // Validate against the main site so a password rotation needs no stock deployment.
  try {
    const result = await fetch(`${site}/`, {
      method: 'POST',
      headers: { Origin: site },
      body: new URLSearchParams({ password: entered }),
      redirect: 'manual',
      signal: AbortSignal.timeout(8000),
    });
    await result.body?.cancel();
    if (result.status === 401) return prompt(request, true);
    if (result.status !== 303 || result.headers.get('Location') !== '/' ||
        !result.headers.get('Set-Cookie')?.startsWith('__Host-jz_site=')) {
      throw new Error('Unexpected main-site login response');
    }
  } catch {
    return new Response('Main-site sign-in is temporarily unavailable.', { status: 503, headers });
  }

  const expires = Math.floor(Date.now() / 1000) + lifetime;
  const signature = await crypto.subtle.sign('HMAC', key, encoder.encode(String(expires)));
  const hex = Array.from(new Uint8Array(signature), byte => byte.toString(16).padStart(2, '0')).join('');
  return new Response(null, {
    status: 303,
    headers: {
      ...headers,
      Location: `/${url.pathname.replace(/^\/+/, '')}${url.search}`,
      'Set-Cookie': `${cookieName}=${expires}.${hex}; Max-Age=${lifetime}; Path=/; Secure; HttpOnly; SameSite=Lax`,
    },
  });
}

export async function authenticate(request, env, url, isApi) {
  if (!env.ASTOCK_SESSION_KEY || !env.ASTOCK_LOGIN_LIMIT) {
    return new Response('Site authentication is not configured.', { status: 503, headers });
  }
  const key = await crypto.subtle.importKey('raw', encoder.encode(env.ASTOCK_SESSION_KEY),
    { name: 'HMAC', hash: 'SHA-256' }, false, ['sign', 'verify']);
  if (request.method === 'POST' && !isApi) return signIn(request, env, url, key);
  if (await validSession(request, key)) return null;
  if (isApi) return Response.json({ error: 'Sign in to Oh My Astock.' }, { status: 401, headers });
  return prompt(request);
}
