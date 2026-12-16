"""Snapshot consistency contracts for scheduled industry ingestion."""

import unittest
from datetime import datetime, timedelta
from unittest.mock import patch

import rotation


class RotationTest(unittest.TestCase):
    def setUp(self):
        self.now = datetime(2026, 12, 16, 10, tzinfo=rotation.CHINA)
        self.boards = [{'category': f'sw1_{n:06}', 'name': str(n)} for n in range(31)]
        self.rows = [
            {'opendate': str(self.now.date() - timedelta(days=n)),
             'avg_changeratio': '0.02', 'netamount': '-1200.5'}
            for n in range(20)
        ]
        self.previous = {'codes': [b['category'] for b in self.boards],
                         'days': {'2026-10-01': [], '2026-12-15': []}}

    def test_correct_overlapping_days_and_exclude_intraday(self):
        boards = self.boards[::-1] + [{'category': 'sw1_210000', 'name': '采掘'}]
        with patch('market.api', return_value=boards), patch('market.sina_flow', return_value=self.rows):
            snapshot = rotation.collect(self.previous, self.now)
        self.assertEqual(snapshot['names'][0], '0')
        self.assertIn('2026-10-01', snapshot['days'])
        self.assertEqual(max(snapshot['days']), '2026-12-15')
        self.assertEqual(snapshot['days']['2026-12-15'], [[0.02, -1200.5]] * 31)

    def test_incomplete_sector_does_not_replace_snapshot(self):
        def history(method, **params):
            return self.rows[2:] if params['bankuai'] == '11/sw1_000000' else self.rows

        with patch('rotation.read_snapshot', return_value=(self.previous, 'version')), \
                patch('market.api', return_value=self.boards), patch('market.sina_flow', history), \
                patch('rotation.blob_request') as write, patch('rotation.datetime') as clock:
            clock.now.return_value = self.now
            with self.assertRaisesRegex(ValueError, 'Incomplete trading dates'):
                rotation.refresh()
            write.assert_not_called()
