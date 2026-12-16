"""Read scheduled market snapshots without loading analytics libraries in the API."""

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
    with rotation.blob_request(name=name, timeout=2) as response:
        return json.load(response)


def serve(path, query):
    """Prefer fresh catalog snapshots, live prices, and explicitly dated fallbacks."""
    minute = int(time.monotonic() // 60)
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
