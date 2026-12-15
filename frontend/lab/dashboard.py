"""Loopback-only session and market service behind the lab nginx gateway."""

import hashlib
import hmac
import json
import os
import secrets
import sys
import time
from http.cookies import SimpleCookie
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from pathlib import Path
from threading import Lock
from urllib.parse import parse_qs, urlsplit

import market

COOKIE = "__Host-astock"
GATEWAY_USER = os.environ.get("STRATEGY_GATEWAY_USER")
PUBLIC_PREVIEW = os.environ.get("STRATEGY_AUTH_MODE") == "none" and not GATEWAY_USER
LIFETIME = 8 * 3600
sessions: dict[str, float] = {}
lock = Lock()


def derive(password: str, salt: bytes) -> bytes:
    """Derive a salted verifier; the plaintext is never persisted."""
    return hashlib.scrypt(
        password.encode(), salt=salt, n=2**15, r=8, p=3, maxmem=64 << 20
    )


class Dashboard(BaseHTTPRequestHandler):
    """Authenticate the dashboard and serve the exchange reports."""

    def reply(self, status, data=None, location=None, cookie=None):
        """Return JSON, a redirect, or an empty auth subrequest response."""
        body = (
            json.dumps(data, ensure_ascii=False).encode() if data is not None else b""
        )
        self.send_response(status)
        if cookie is not None:
            self.send_header(
                "Set-Cookie",
                f"{COOKIE}={cookie}; Path=/; Secure; HttpOnly; SameSite=Lax; Max-Age={LIFETIME if cookie else 0}",
            )
        if location:
            self.send_header("Location", location)
        self.send_header("Content-Type", "application/json; charset=utf-8")
        self.send_header("Content-Length", str(len(body)))
        self.send_header("Cache-Control", "no-store")
        self.end_headers()
        self.wfile.write(body)

    def session(self):
        """Read the opaque session id set by this host."""
        cookie = SimpleCookie(self.headers.get("Cookie", "")).get(COOKIE)
        return cookie.value if cookie else ""

    def do_POST(self):
        """Accept password form submissions and revoke sessions on logout."""
        if self.headers.get("Sec-Fetch-Site") == "cross-site":
            return self.reply(403)
        if PUBLIC_PREVIEW:
            if self.path == "/logout":
                return self.reply(303, location="/")
            return self.reply(405)
        if GATEWAY_USER:
            if self.path == '/logout':
                return self.reply(303, location=os.environ['STRATEGY_LOGOUT_URL'])
            return self.reply(403)
        if self.path == "/logout":
            with lock:
                sessions.pop(self.session(), None)
            return self.reply(303, location="/login", cookie="")
        if (
            self.path != "/session"
            or self.headers.get_content_type() != "application/x-www-form-urlencoded"
        ):
            return self.reply(400)
        size = int(self.headers.get("Content-Length", 0))
        if not 0 < size <= 1024:
            return self.reply(400)
        password = parse_qs(self.rfile.read(size).decode("ascii")).get(
            "password", [""]
        )[0]
        verifier = Path("/auth/verifier").read_bytes()
        if not hmac.compare_digest(derive(password, verifier[:16]), verifier[16:]):
            return self.reply(303, location="/login?error=1")
        token = secrets.token_urlsafe(32)
        with lock:
            now = time.monotonic()
            for key in list(sessions):
                if sessions[key] <= now:
                    del sessions[key]
            sessions.pop(self.session(), None)
            sessions[token] = now + LIFETIME
        self.reply(303, location="/", cookie=token)

    def do_GET(self):
        """Handle the internal nginx session check and dashboard data queries."""
        if self.path == "/health":
            return self.reply(204 if PUBLIC_PREVIEW or GATEWAY_USER or Path("/auth/verifier").is_file() else 503)
        if GATEWAY_USER:
            # Only the authenticated ingress may reach nginx in this mode.
            if self.headers.get_all('Remote-User') != [GATEWAY_USER]:
                return self.reply(403)
        elif not PUBLIC_PREVIEW and sessions.get(self.session(), 0) <= time.monotonic():
            return self.reply(401)
        if self.path == "/auth":
            return self.reply(204)
        url = urlsplit(self.path)
        query = parse_qs(url.query)
        try:
            result = market.api(url.path, query)
            if result is None:
                return self.reply(404)
        except (OSError, ValueError, KeyError, IndexError, TypeError) as error:
            self.log_error("Report unavailable: %s", error)
            return self.reply(502)
        self.reply(200, result)


if __name__ == "__main__":
    if sys.argv[1:] == ["--verifier"]:
        phrase = sys.stdin.readline().rstrip("\r\n")
        if not phrase:
            raise SystemExit("Password required")
        salt = secrets.token_bytes(16)
        sys.stdout.buffer.write(salt + derive(phrase, salt))
    else:
        ThreadingHTTPServer(("127.0.0.1", 8001), Dashboard).serve_forever()
