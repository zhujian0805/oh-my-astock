"""Provider failover, snapshot and collector contracts."""

import json
import unittest
from datetime import date, timedelta
from unittest.mock import patch

import market
import refresh_market
import snapshots


class MarketTest(unittest.TestCase):
    def test_limit_overview_uses_actual_sessions_and_dated_traded_quotes(self):
        # Monday's comparison is against Friday. A stale or suspended ticker must not enter the mean.
        day = '2026-12-28'
        prior = '2026-12-25'
        index = {'data': {'sh000001': {'day': [[prior], [day]]}}}
        pools = {(day, 'up'): {'sh600001'}, (day, 'down'): set(),
                 (prior, 'up'): {'sh600001', 'sz000001'},
                 (prior, 'down'): {'sh600002', 'sz000002'}}

        def tick(symbol, stamp, volume, percent):
            fields = [''] * 33
            fields[6], fields[30], fields[32] = volume, stamp, percent
            return f'v_{symbol}="{"~".join(fields)}";'

        raw = ''.join([tick('sh600001', '20261228143200', '100', '2.25'),
                       tick('sz000001', '20261225150000', '100', '9.99'),
                       tick('sh600002', '20261228143200', '100', '-3.50'),
                       tick('sz000002', '20261228143200', '0', '0.00')]).encode()
        with patch('market.today', return_value=date(2026, 12, 28)), \
                patch('market.daily', return_value=index), \
                patch('market.limit_pool', side_effect=lambda day, side: pools[day, side]), \
                patch('market.fetch', return_value=raw):
            result = market.limit_overview.__wrapped__(0)
        self.assertEqual((result['date'], result['previous_date']), (day, prior))
        self.assertEqual(result['counts'], {'up': 1, 'down': 0})
        self.assertEqual(result['previous']['up'],
                         {'total': 2, 'sample': 1, 'average': 2.25, 'rising': 1, 'falling': 0})
        self.assertEqual(result['previous']['down'],
                         {'total': 2, 'sample': 1, 'average': -3.5, 'rising': 0, 'falling': 1})

    def test_price_limit_pool_rejects_truncated_responses(self):
        payload = {'rc': 0, 'data': {'pool': [], 'tc': 1}}
        with patch('market.fetch', return_value=json.dumps(payload)):
            with self.assertRaisesRegex(ValueError, 'Incomplete'):
                market.limit_pool('2026-12-28', 'down')

    def test_same_day_collection_uses_latest_feed_only_for_tencent(self):
        day = date(2026, 12, 16)
        first = day - timedelta(days=729)
        with patch('market.today', return_value=day), patch('market.qq_daily', side_effect=TimeoutError) as qq, \
                patch('market.eastmoney_daily', return_value={}) as em:
            with self.assertRaises(ValueError):
                refresh_market.collect_daily('000001', day)
            qq.assert_called_once_with('sz000001', first, '', 640)
            em.assert_called_once_with('sz000001', first, day, 640)

    def test_collector_retries_stale_success_without_mixing_adjustments(self):
        day = date(2026, 12, 16)
        rows = [[str(day - timedelta(days=i)), 10, 11, 12, 9, 100] for i in reversed(range(250))]
        stale = {'data': {'sz000001': {'qfqday': [[rows[-2][0], 15, 16, 18, 14, 100]]}}}
        fresh = {'data': {'sz000001': {'qfqday': rows}}}
        with patch('market.qq_daily', return_value=stale), patch('market.eastmoney_daily', return_value=fresh):
            self.assertEqual(refresh_market.collect_daily('000001', day), rows)

    def test_eastmoney_ignoring_requested_limit(self):
        bars = json.dumps({'data': {'code': '600000', 'name': '浦发银行',
                                    'klines': ['2026-01-04,9,10,11,8,120', '2026-01-05,10,11,12,8,123']}})
        with patch('market.fetch', side_effect=[bars, TimeoutError()]):
            data = market.eastmoney_daily('sh600000', '', '', 1)['data']['sh600000']
        self.assertEqual(len(data['qfqday']), 1)
        self.assertEqual(data['qfqday'][0][0], '2026-01-05')
        self.assertFalse(data['qt']['sh600000'][30])

    def test_bad_tencent_payload_uses_adjusted_bars_and_sina_lots(self):
        fields = ['浦发银行', '10', '9', '11', '12', '8', '', '', '12300'] + [''] * 21
        fields += ['2026-01-05', '14:30:00']
        tick = ('var hq_str_sh600000="' + ','.join(fields) + '";').encode('gb18030')
        bars = json.dumps({'data': {'code': '600000', 'name': '浦发银行',
                                    'klines': ['2026-01-05,10,11,12,8,123,1000']}})
        with patch('market.fetch', side_effect=[b'{"code":0}', bars, tick]) as upstream:
            data = market.api('/api/market/quote/sh600000', {})['data']['sh600000']
        self.assertEqual(upstream.call_args_list[1].args[1]['fqt'], 1)
        self.assertEqual(data['qt']['sh600000'][30], '20260105143000')
        self.assertEqual(float(data['qt']['sh600000'][6]), 123)
        self.assertEqual(data['qfqday'][0][-1], '123')

    @patch.dict('os.environ', ROTATION_BLOB_URL='https://example.invalid/sw1.json')
    def test_snapshot_bounds_and_units(self):
        snapshot = {'as_of': '2026-01-05', 'data': [['2026-01-05', 10, 11, 12, 8, 123]]}
        path = '/api/stocks/600000/historical'
        query = {'start_date': ['2026-01-05'], 'end_date': ['2026-01-05']}
        with patch('market.daily', side_effect=market.RateLimited(31)), patch('snapshots.batch', return_value={}), \
                patch('snapshots.read', return_value=snapshot):
            result = snapshots.serve(path, query)
            self.assertEqual(result['data'][0]['volume'], 12300)
            self.assertEqual(result['as_of'], '2026-01-05')
            query['start_date'] = ['2025-12-30']
            with self.assertRaises(market.RateLimited):
                snapshots.serve(path, query)

    def test_parquet_and_trailing_returns(self):
        rows = [[str(date(2025, 1, 1) + timedelta(days=i)), 1, 100 + i, 121, 1, 200] for i in range(21)]
        parquet, summary = refresh_market.analyze({'600000': rows})
        self.assertEqual(parquet[:4], b'PAR1')
        self.assertAlmostEqual(summary[0]['return_20d'], 0.2)

    @patch.dict('os.environ', MARKET_CODES='600000')
    def test_short_feed_never_publishes_summary(self):
        with patch('market.catalog', return_value=[]), patch('market.overview', return_value={'data': []}), \
                patch('market.shanghai', return_value={'date': '2026-01-05'}), \
                patch('market.daily', return_value={'data': {'sh600000': {'day': []}}}), \
                patch('refresh_market.publish') as publish:
            with self.assertRaisesRegex(RuntimeError, '600000'):
                refresh_market.refresh()
            publish.assert_not_called()
