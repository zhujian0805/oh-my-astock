"""Resumable all-share collection. Each checkpoint holds one stable code suffix."""

import csv
import gzip
import json
import math
import tempfile
from collections import defaultdict
from concurrent.futures import ThreadPoolExecutor
from datetime import date, datetime, timedelta
from pathlib import Path
from urllib.error import HTTPError

import market
import rotation
import snapshots
from refresh_market import failure, publish


def load_batch(name):
    """Read a checkpoint with its version so parallel retries cannot overwrite it."""
    try:
        with rotation.blob_request(name=name) as response:
            return json.loads(gzip.decompress(response.read())), response.headers['ETag']
    except HTTPError as exc:
        if exc.code != 404 or exc.headers.get('x-ms-error-code') != 'BlobNotFound':
            raise
        return {'data': {}, 'as_of': ''}, None


def candles(code, start, day):
    """Read adjusted daily bars, accepting shorter histories for recent listings."""
    prefix = 'sh' if code.startswith('6') else 'sz' if code[0] in '03' else 'bj'
    symbol = prefix + code
    end = '' if day == market.today() else day
    limit = min(640, (day - start).days + 2)
    item = market.daily(symbol, start, end, limit)['data'][symbol]
    rows = []
    for row in item.get('qfqday', item.get('day', [])):
        if not str(start) <= row[0] <= str(day):
            continue
        opening, close, high, low, volume = map(float, row[1:6])
        if volume == 0:
            continue
        # Forward adjustment can legitimately make older prices non-positive.
        if not low <= min(opening, close) <= max(opening, close) <= high:
            raise ValueError('Invalid price range')
        rows.append([row[0], opening, close, high, low, volume])
    if not rows:
        raise ValueError('No traded sessions')
    return rows


def update(code, old, day):
    """Merge overlapping windows, rebuilding only on a gap or adjustment change."""
    if old and old[-1][0] == str(day):
        return old, 'cached'
    floor = day - timedelta(days=729)
    if old:
        last = date.fromisoformat(old[-1][0])
        if last > day:
            raise ValueError('Session regression')
        if last >= floor:
            recent = candles(code, max(floor, last - timedelta(days=7)), day)
            overlap = {r[0]: r for r in recent}
            matches = old[-1][0] in overlap and all(
                all(math.isclose(a, b, abs_tol=0.0001) for a, b in zip(r[1:5], overlap[r[0]][1:5]))
                for r in old if r[0] in overlap
            )
            if matches:
                merged = {r[0]: r for r in old if r[0] >= str(floor)}
                merged.update(overlap)
                return [merged[k] for k in sorted(merged)], 'incremental'
    full = candles(code, floor, day)
    dates = {r[0] for r in full}
    if old and any(r[0] not in dates for r in old if r[0] >= str(floor)):
        raise ValueError('Incomplete replacement history')
    return full, 'rebuilt' if old else 'backfilled'


def parquet(series):
    """Encode a bounded partition without constructing a full-market DataFrame."""
    import duckdb

    with tempfile.TemporaryDirectory() as folder, duckdb.connect(config={
        'threads': 1, 'memory_limit': '256MB',
    }) as db:
        source = Path(folder) / 'bars.csv'
        target = Path(folder) / 'bars.parquet'
        with source.open('w', newline='') as stream:
            writer = csv.writer(stream)
            for code, rows in series.items():
                writer.writerows((code, *row) for row in rows)
        columns = {'code': 'VARCHAR', 'day': 'DATE', 'open_price': 'DOUBLE',
                   'close_price': 'DOUBLE', 'high_price': 'DOUBLE', 'low_price': 'DOUBLE',
                   'volume_lots': 'DOUBLE'}
        db.read_csv(str(source), header=False, columns=columns).write_parquet(str(target), compression='zstd')
        return target.read_bytes()


def process(codes, day, pool, counts):
    """Commit Parquet before advancing the checkpoint; skipped rows remain retryable."""
    name = snapshots.partition(codes[0])
    previous, etag = load_batch(name)
    if previous['as_of'] > str(day):
        raise ValueError('Checkpoint newer than exchange session')
    old = previous['data']

    def fetch(code):
        try:
            return update(code, old.get(code), day)
        except market.PROVIDER_ERRORS as exc:
            return old.get(code), failure(exc)

    series = {}
    failures = {}
    for code, (rows, state) in zip(codes, pool.map(fetch, codes)):
        if state in ('cached', 'backfilled', 'rebuilt', 'incremental'):
            counts[state] += 1
        else:
            failures[code] = state
        if rows:
            series[code] = rows
    if series and series != old:
        publish(f'universe/history/{codes[0][-2:]}.parquet', parquet(series), str(day))
        payload = json.dumps({'as_of': str(day), 'data': series}, separators=(',', ':'), allow_nan=False)
        with rotation.blob_request(gzip.compress(payload.encode(), compresslevel=3), etag, name=name):
            pass
    return series, failures


def run(status, started):
    """Refresh all three exchanges; publish coverage separately from current quotes."""
    today = market.today()
    day = date.fromisoformat(market.shanghai(False, '')['date'])
    if day > today:
        raise ValueError('Future session')
    catalog = market.catalog(today) + market.catalog(today, True)
    names = {r['code']: r['name'] for r in catalog}
    if len(names) != len(catalog) or len(names) < 5000 or len(market.catalog(today, True)) < 200:
        raise ValueError('Incomplete listing universe')
    groups = defaultdict(list)
    for code in sorted(names):
        groups[code[-2:]].append(code)
    counts = defaultdict(int)
    status.update(stage='collecting', session=str(day), total=len(names), counts=counts,
                  batches=0, current=0, stale=0, missing=0, failed=0)
    summary, latest, failures = [], {}, {}
    with ThreadPoolExecutor(max_workers=4) as pool:
        for _, codes in sorted(groups.items()):
            series, errors = process(codes, day, pool, counts)
            failures.update(errors)
            for code in codes:
                rows = series.get(code)
                if not rows:
                    status['missing'] += 1
                    continue
                last = rows[-1]
                if last[0] == str(day):
                    latest[code] = [last]
                else:
                    status['stale'] += 1
                gain = last[2] / rows[-21][2] - 1 if len(rows) >= 21 and rows[-21][2] > 0 else None
                summary.append({'code': code, 'name': names[code], 'as_of': last[0],
                                'close': last[2], 'return_20d': gain})
            status.update(batches=status['batches'] + 1, current=len(latest), failed=len(failures),
                          examples=dict(list(failures.items())[:10]))
            if status['batches'] == 1 or status['batches'] % 5 == 0:
                publish('universe/status.json', status, started)
            if len(errors) == len(codes) and all(e == 'RateLimited' for e in errors.values()):
                raise RuntimeError('Providers throttled')
    if len(latest) < len(names) * 0.98:
        raise ValueError('Insufficient same-session coverage')
    status['stage'] = 'publishing'
    publish(f'universe/sessions/{day}.parquet', parquet(latest), str(day))
    publish('universe/summary.json', {'data': sorted(summary, key=lambda r: r['code']),
            'adjustment': 'qfq', 'total': len(names), 'current': len(latest),
            'missing': sorted(names.keys() - {r['code'] for r in summary}),
            'stale': status['stale']}, str(day))
    status['stage'] = 'partial' if failures else 'finished'


def main():
    """Keep the last usable summary available during failures and retries."""
    started = datetime.now(rotation.CHINA).isoformat()
    status = {'stage': 'starting'}
    publish('universe/status.json', status, started)
    try:
        run(status, started)
    except Exception as exc:
        status['error'] = failure(exc)
        raise
    finally:
        print(json.dumps(status), flush=True)
        publish('universe/status.json', status, started)


if __name__ == '__main__':
    main()
