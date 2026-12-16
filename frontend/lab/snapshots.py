"""Read scheduled market snapshots without loading analytics libraries in the API."""

import gzip
import json
import os
import re
import time
from datetime import date
from functools import lru_cache

import market
import rotation

REPORTS = ('sse-summary', 'sse-daily-deals', 'szse-summary', 'security-categories')


@lru_cache(maxsize=16)
def read(name, minute):
    """Bound replica-local reuse to one minute; failures are never cached."""
    with rotation.blob_request(name=name, timeout=5) as response:
        return json.load(response)


def partition(code):
    """Keep a symbol in the same batch as listings enter and leave the market."""
    return f'universe/batches/{code[-2:]}.json.gz'


@lru_cache(maxsize=3)
def batch(name, minute):
    """Bound memory separately from small dashboard snapshots."""
    with rotation.blob_request(name=name, timeout=5) as response:
        return json.loads(gzip.decompress(response.read()))['data']


def archived(code, minute):
    """Serve the last actual trading date, including for suspended securities."""
    rows = batch(partition(code), minute).get(code)
    if not rows:
        return None
    return {'stock_code': code, 'source': 'snapshot', 'adjustment': 'qfq',
            'as_of': rows[-1][0], 'data': rows}


def serve(path, query):
    """Prefer fresh catalog snapshots, live prices, and explicitly dated fallbacks."""
    minute = int(time.monotonic() // 60)
    if path == '/api/market/universe-status':
        return read('universe/status.json', minute)
    if path == '/api/market/universe-summary':
        summary = read('universe/summary.json', minute)
        if 'offset' not in query and 'limit' not in query:
            return summary
        rows = summary['data']
        offset = max(0, int(query.get('offset', ['0'])[0]))
        limit = min(1000, max(1, int(query.get('limit', ['500'])[0])))
        return dict(summary, data=rows[offset:offset + limit], pagination={
            'total': len(rows), 'offset': offset, 'limit': limit, 'has_more': offset + limit < len(rows),
        })
    archive = re.fullmatch(r'/api/market/archive/([03648][0-9]{5}|92[0-9]{4})', path)
    if archive:
        return archived(archive[1], minute)
    if path == '/api/market/daily-summary':
        return read('summary.json', minute)
    if path == '/api/market/refresh-status':
        return read('status.json', minute)
    if not os.getenv('ROTATION_BLOB_URL'):
        return market.api(path, query)
    if path == '/api/stocks':
        cached = None
        try:
            cached = read('catalog.json', minute)
        except market.PROVIDER_ERRORS:
            pass
        if not cached or cached['as_of'] != str(market.today()):
            try:
                return market.api(path, query)
            except market.PROVIDER_ERRORS:
                if not cached:
                    raise
        result = market.api(path, query, stock_list=cached['data'])
        return dict(result, source='snapshot', as_of=cached['as_of'])
    quote = re.fullmatch(r'/api/market/quote/((?:sh6|sz[03])[0-9]{5})', path)
    history = re.fullmatch(r'/api/stocks/([036][0-9]{5})/historical', path)
    report = path.removeprefix('/api/market/')
    try:
        return market.api(path, query)
    except market.PROVIDER_ERRORS as original:
        if not (quote or history or report in REPORTS):
            raise
        try:
            if report in REPORTS:
                return read(report + '.json', minute)
            code = quote[1][2:] if quote else history[1]
            try:
                snapshot = archived(code, minute)
            except market.PROVIDER_ERRORS:
                snapshot = None
            if not snapshot:
                snapshot = read('daily/' + code + '.json', minute)
            rows = snapshot['data']
            if quote:
                return {'code': 0, 'source': 'snapshot', 'as_of': snapshot['as_of'],
                        'data': {quote[1]: {'qfqday': rows[-250:]}}}
            start, end = (date.fromisoformat(query[key][0]) for key in ('start_date', 'end_date'))
            end = min(end, market.today())
            if not rows[0][0] <= str(start) <= str(end) <= rows[-1][0]:
                raise ValueError('Snapshot does not cover requested dates')
            selected = [r for r in rows if str(start) <= r[0] <= str(end)]
            return dict(market.history_result(code, start, end, selected),
                        source='snapshot', as_of=snapshot['as_of'])
        except market.PROVIDER_ERRORS:
            raise original from None
