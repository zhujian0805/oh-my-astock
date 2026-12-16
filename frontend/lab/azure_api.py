"""Serve the personal dashboard API behind the Cloudflare Worker."""

import gzip
import hmac
import json
import os
import re
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from urllib.parse import parse_qs, urlsplit

import market
import rotation
import snapshots


class MarketAPI(BaseHTTPRequestHandler):
    def reply(self, status, data=None, retry_after=None):
        body = json.dumps(data, ensure_ascii=False, separators=(',', ':')).encode() if data is not None else b""
        encodings = self.headers.get('Accept-Encoding', '').lower().split(',')
        compressed = len(body) > 4096 and any(e.strip() == 'gzip' for e in encodings)
        if compressed:
            body = gzip.compress(body, compresslevel=3)
        self.send_response(status)
        self.send_header('Vary', 'Accept-Encoding')
        if compressed:
            self.send_header('Content-Encoding', 'gzip')
        self.send_header("Content-Type", "application/json; charset=utf-8")
        self.send_header("Content-Length", str(len(body)))
        self.send_header("Cache-Control", "no-store")
        if retry_after is not None:
            self.send_header("Retry-After", str(retry_after))
        self.end_headers()
        if body:
            self.wfile.write(body)

    def do_GET(self):
        url = urlsplit(self.path)
        if url.path == "/health":
            return self.reply(204)

        provided = self.headers.get("X-Astock-Origin-Key", "").encode()
        if not hmac.compare_digest(provided, self.server.origin_key):
            return self.reply(403)

        try:
            symbol = re.fullmatch(r"/flow/(sh6[0-9]{5}|sz[03][0-9]{5})", url.path)
            if url.path == '/api/market/rotation':
                result, _ = rotation.read_snapshot()
            elif symbol:
                result = json.loads(market.fetch(
                    "https://vip.stock.finance.sina.com.cn/quotes_service/api/json_v2.php/MoneyFlow.ssi_ssfx_flzjtj",
                    {"daima": symbol[1]},
                ))
            else:
                result = snapshots.serve(url.path, parse_qs(url.query))
        except market.RateLimited as error:
            return self.reply(429, {"error": "Market provider rate limited"}, error.seconds)
        except market.PROVIDER_ERRORS as error:
            self.log_error("Market data unavailable: %s", error)
            return self.reply(502, {"error": "Market data unavailable"})

        return self.reply(404) if result is None else self.reply(200, result)


if __name__ == "__main__":
    key = os.environ.get("ASTOCK_ORIGIN_KEY")
    if not key:
        raise SystemExit("ASTOCK_ORIGIN_KEY is required")
    server = ThreadingHTTPServer(("0.0.0.0", 8080), MarketAPI)
    server.origin_key = key.encode()
    server.serve_forever()
