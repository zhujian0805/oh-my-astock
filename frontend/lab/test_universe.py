"""Contracts for the restartable, incremental all-share archive."""

import gzip
import json
from http.client import HTTPConnection
from http.server import ThreadingHTTPServer
from threading import Thread
import tempfile
import unittest
from collections import defaultdict
from concurrent.futures import ThreadPoolExecutor
from datetime import date, timedelta
from unittest.mock import patch

import snapshots
import universe
import azure_api


class UniverseTest(unittest.TestCase):
    def test_full_gzip_and_paginated_reads_match(self):
        server = ThreadingHTTPServer(('127.0.0.1', 0), azure_api.MarketAPI)
        server.origin_key = b'local'
        self.addCleanup(server.server_close)
        Thread(target=server.serve_forever, daemon=True).start()
        self.addCleanup(server.shutdown)
        rows = [{'code': f'{i:06}', 'name': '测试'} for i in range(5581)]
        path = '/api/market/universe-summary'
        with patch('snapshots.read', return_value={'data': rows}):
            client = HTTPConnection(*server.server_address, timeout=5)
            self.addCleanup(client.close)
            client.request('GET', path, headers={'X-Astock-Origin-Key': 'local', 'Accept-Encoding': 'gzip'})
            response = client.getresponse()
            self.assertEqual(response.getheader('Content-Encoding'), 'gzip')
            full = json.loads(gzip.decompress(response.read()))['data']
            pages = [snapshots.serve(path, {'offset': [str(i)], 'limit': ['1000']}) for i in range(0, 5581, 1000)]
            self.assertEqual(full, [r for page in pages for r in page['data']])
            self.assertEqual(len(full), 5581)
            self.assertFalse(pages[-1]['pagination']['has_more'])

    day = date(2026, 12, 16)
    old = [['2026-12-11', 8, 9, 10, 7, 200], ['2026-12-15', 10, 11, 12, 9, 300]]
    latest = ['2026-12-16', 11, 12, 13, 10, 400]

    def test_beijing_history_uses_effective_factors_and_converts_shares(self):
        bars = [{'day': d, 'open': '12', 'close': '14', 'high': '16', 'low': '10', 'volume': '12345'}
                for d in ('2026-12-15', '2026-12-16')]
        factors = b'var bj920001qfq={"data":[{"d":"1900-01-01","f":"2"},{"d":"2026-12-16","f":"1"}]} /* end */'
        with patch('market.fetch', side_effect=[json.dumps(bars).encode(), factors]):
            rows = universe.candles('920001', date(2026, 12, 15), self.day)
        self.assertEqual(rows, [['2026-12-15', 6, 7, 8, 5, 123.45],
                                ['2026-12-16', 12, 14, 16, 10, 123.45]])

    def test_incremental_overlap_and_same_session_restart(self):
        with patch('universe.candles', return_value=[self.old[-1], self.latest]) as fetch:
            rows, state = universe.update('000001', self.old, self.day)
            self.assertEqual((rows, state), (self.old + [self.latest], 'incremental'))
            self.assertEqual(universe.update('000001', rows, self.day), (rows, 'cached'))
            fetch.assert_called_once_with('000001', date(2026, 12, 8), self.day)

    def test_rebase_and_reject_truncated_replacement(self):
        adjusted = [[r[0], *[v - 1 for v in r[1:5]], r[5]] for r in self.old] + [self.latest]
        with patch('universe.candles', side_effect=[adjusted[1:], adjusted]) as fetch:
            self.assertEqual(universe.update('000001', self.old, self.day), (adjusted, 'rebuilt'))
            self.assertEqual(fetch.call_args.args[1], self.day - timedelta(days=729))
        with patch('universe.candles', return_value=[self.latest]):
            with self.assertRaisesRegex(ValueError, 'Incomplete replacement'):
                universe.update('000001', self.old, self.day)

    def test_failure_preserves_prior_rows_and_publishes_valid_peers(self):
        prior = {'data': {'000001': self.old}, 'as_of': '2026-12-15'}
        with patch('universe.load_batch', return_value=(prior, 'v1')), \
                patch('universe.candles', side_effect=[TimeoutError(), [self.latest]]), \
                patch('universe.publish') as publish, patch('rotation.blob_request') as write, \
                ThreadPoolExecutor(1) as workers:
            data, errors = universe.process(['000001', '920001'], self.day, workers, defaultdict(int))
        self.assertEqual(errors, {'000001': 'TimeoutError'})
        self.assertEqual(data, {'000001': self.old, '920001': [self.latest]})
        self.assertEqual(write.call_args.args[1], 'v1')
        self.assertEqual(json.loads(gzip.decompress(write.call_args.args[0]))['data'], data)
        import duckdb
        with tempfile.NamedTemporaryFile(suffix='.parquet') as f, duckdb.connect() as db:
            f.write(publish.call_args.args[1])
            f.flush()
            self.assertEqual(db.execute('SELECT code, count(*) FROM read_parquet(?) GROUP BY code ORDER BY code',
                                        [f.name]).fetchall(), [('000001', 2), ('920001', 1)])

    def test_archive_uses_actual_session_for_suspended_stock(self):
        with patch('snapshots.batch', return_value={'920001': self.old}):
            data = snapshots.serve('/api/market/archive/920001', {})
            self.assertEqual(data['as_of'], '2026-12-15')
            self.assertIsNone(snapshots.serve('/api/market/archive/920002', {}))

    def test_outage_never_replaces_summary(self):
        def listings(day, beijing=False):
            return [{'code': str(920000 + i if beijing else 600000 + i)}
                    | {'name': 'A'} for i in range(300 if beijing else 5000)]
        with patch('market.catalog', listings), patch('market.today', return_value=self.day), \
                patch('market.shanghai', return_value={'date': str(self.day)}), \
                patch('universe.process', return_value=({}, {})), patch('universe.publish') as publish:
            with self.assertRaisesRegex(ValueError, 'Insufficient'):
                universe.run({}, 'start')
        self.assertEqual({c.args[0] for c in publish.call_args_list}, {'universe/status.json'})
