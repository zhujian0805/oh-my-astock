"""Build independently versioned dashboard snapshots and a watchlist Parquet archive."""

import json
import os
import re
import tempfile
from datetime import date, datetime, timedelta
from pathlib import Path
from urllib.error import HTTPError

import market
import rotation
import snapshots


def publish(name, payload, as_of):
    """Reject older runs and race-safe replace using the previous blob's ETag."""
    etag = None
    try:
        with rotation.blob_request(name=name) as response:
            etag = response.headers['ETag']
            if not name.endswith('.parquet') and json.load(response)['as_of'] > as_of:
                raise ValueError('Regressing snapshot: ' + name)
    except HTTPError as error:
        if error.code != 404 or error.headers.get('x-ms-error-code') != 'BlobNotFound':
            raise
    if not isinstance(payload, bytes):
        payload = json.dumps(dict(payload, as_of=as_of), ensure_ascii=False, allow_nan=False).encode()
    with rotation.blob_request(payload, etag, name=name):
        pass


def collect_daily(code, day):
    """Re-read a full adjusted window so corporate actions never mix adjustment bases."""
    symbol = ('sh' if code.startswith('6') else 'sz') + code
    data = market.daily(symbol, day - timedelta(days=729), day, 640,
                        required_session=day)['data'][symbol]
    rows = [[r[0], *map(float, r[1:6])] for r in data.get('qfqday', data.get('day', []))]
    if len(rows) < 250 or rows[-1][0] != str(day):
        raise ValueError('Short or stale daily series: ' + code)
    for _, opening, close, high, low, volume in rows:
        if not (0 < low <= min(opening, close) <= max(opening, close) <= high and volume > 0):
            raise ValueError('Invalid prices: ' + code)
    return rows


def analyze(series):
    """Persist typed candles and compute trailing returns in a memory-limited job."""
    import duckdb

    with tempfile.TemporaryDirectory() as folder, duckdb.connect(config={'threads': 1, 'memory_limit': '256MB'}) as db:
        path = Path(folder) / 'daily.parquet'
        db.execute('CREATE TABLE bars(code VARCHAR, day DATE, open_price DOUBLE, close_price DOUBLE, '
                   'high_price DOUBLE, low_price DOUBLE, volume_lots DOUBLE)')
        db.executemany('INSERT INTO bars VALUES (?, ?, ?, ?, ?, ?, ?)',
                       [(code, *row) for code, rows in series.items() for row in rows])
        db.table('bars').write_parquet(str(path), compression='zstd')
        db.read_parquet(str(path)).create_view('history')
        rows = db.execute('''
            SELECT code, close_price, close_price / lag(close_price, 20) OVER w - 1
            FROM history WINDOW w AS (PARTITION BY code ORDER BY day)
            QUALIFY row_number() OVER (PARTITION BY code ORDER BY day DESC) = 1 ORDER BY code
        ''').fetchall()
        return path.read_bytes(), [{'code': code, 'close': close, 'return_20d': gain}
                                   for code, close, gain in rows]


def failure(exc):
    """Keep only public error categories in shared diagnostics."""
    if isinstance(exc, HTTPError):
        return f'HTTP {exc.code}'
    return type(exc).__name__


def refresh(status=None):
    """Publish complete datasets independently; fail the execution on any missing set."""
    today = market.today()
    codes = sorted(set(os.environ['MARKET_CODES'].split(',')))
    if len(codes) > 50 or any(not re.fullmatch('[036][0-9]{5}', c) for c in codes):
        raise ValueError('Expected up to 50 Shanghai/Shenzhen stock codes')
    if status is None:
        status = {}
    failures = status['failures'] = {}
    status['stage'] = 'catalog'
    try:
        catalog = market.catalog(today)
        if len({s['code'] for s in catalog if s['name']}) != len(catalog) or len(catalog) < 4500:
            raise ValueError('Incomplete stock catalog')
        publish('catalog.json', {'data': catalog}, str(today))
    except market.PROVIDER_ERRORS as exc:
        failures['catalog'] = failure(exc)
    for report in snapshots.REPORTS:
        try:
            result = market.overview(report)
            period = result['data'][0]['统计期']
            publish(report + '.json', dict(result, source='snapshot'), period)
        except market.PROVIDER_ERRORS as exc:
            failures[report] = failure(exc)
    status['stage'] = 'exchange-date'
    day = date.fromisoformat(market.shanghai(False, '')['date'])
    status['session'] = str(day)
    if day > today:
        raise ValueError('Future exchange date')
    series = {}
    for code in codes:
        try:
            status['stage'] = 'collect'
            rows = collect_daily(code, day)
            status['stage'] = 'publish'
            publish('daily/' + code + '.json', {'data': rows}, str(day))
            series[code] = rows
        except market.PROVIDER_ERRORS as exc:
            failures[code] = status['stage'] + ': ' + failure(exc)
    if len(series) == len(codes):
        status['stage'] = 'analyze'
        parquet, summary = analyze(series)
        status['stage'] = 'archive'
        publish(f'archive/{day}.parquet', parquet, str(day))
        status['stage'] = 'summary'
        publish('summary.json', {'data': summary, 'adjustment': 'qfq'}, str(day))
    status['stage'] = 'finished'
    if failures:
        raise RuntimeError('Failed datasets: ' + ', '.join(failures))


if __name__ == '__main__':
    started = datetime.now(rotation.CHINA).isoformat()
    status = {'stage': 'starting'}
    try:
        refresh(status)
    except Exception as exc:
        status['error'] = failure(exc)
        raise
    finally:
        print(json.dumps(status), flush=True)
        publish('status.json', status, started)
