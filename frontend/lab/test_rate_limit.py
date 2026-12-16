"""Exercise provider throttling through the actual API handler."""

import unittest
from http.client import HTTPConnection
from http.server import ThreadingHTTPServer
from threading import Thread
from unittest.mock import patch
from urllib.error import HTTPError

import azure_api
import market


class RateLimitTest(unittest.TestCase):
    def test_retry_after(self):
        with patch('market.time.time', return_value=100):
            self.assertEqual(market.retry_seconds('Thu, 01 Jan 1970 00:02:00 GMT'), 20)
        self.assertEqual(market.retry_seconds(''), 60)

    def test_quote_throttle_and_recovery(self):
        server = ThreadingHTTPServer(('127.0.0.1', 0), azure_api.MarketAPI)
        server.origin_key = b'test'
        self.addCleanup(server.server_close)
        Thread(target=server.serve_forever, daemon=True).start()
        self.addCleanup(server.shutdown)
        error = HTTPError('https://ifzq.gtimg.cn', 429, 'limited', {'Retry-After': '30'}, None)
        with patch.dict(market._cooldowns, clear=True), patch('market.urlopen') as upstream:
            upstream.side_effect = error
            for now, expected in [(100, '30'), (110, '20')]:
                with patch('market.time.monotonic', return_value=now):
                    client = HTTPConnection(*server.server_address, timeout=3)
                    client.request('GET', '/api/market/quote/sh600000', headers={'X-Astock-Origin-Key': 'test'})
                    response = client.getresponse()
                    self.assertEqual(response.status, 429)
                    self.assertEqual(response.getheader('Retry-After'), expected)
                    response.read()
                    client.close()
            # Each host should receive exactly one request before its cooldown.
            self.assertEqual([c.args[0].host for c in upstream.call_args_list],
                             ['ifzq.gtimg.cn', 'push2his.eastmoney.com'])
            upstream.side_effect = None
            upstream.return_value.__enter__.return_value.read.return_value = b'{"code":0}'
            with patch('market.time.monotonic', return_value=131):
                self.assertEqual(market.qq_daily('sh600000'), {'code': 0})
