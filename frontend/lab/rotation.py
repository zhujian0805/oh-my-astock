"""Daily industry history, shared by the scheduled writer and read-only APIs."""

import json
import math
import os
from concurrent.futures import ThreadPoolExecutor
from datetime import date, datetime, timedelta, timezone
from email.utils import formatdate
from urllib.error import HTTPError
from urllib.parse import urlencode
from urllib.request import Request, urlopen

import market

CHINA = timezone(timedelta(hours=8))


def blob_request(data=None, condition=None, *, name=None, timeout=12):
    """Use the app's managed identity, scoped to the private rotation container."""
    query = urlencode({'resource': 'https://storage.azure.com/', 'api-version': '2019-08-01',
                       'client_id': os.environ['ROTATION_CLIENT_ID']})
    identity = Request(os.environ['IDENTITY_ENDPOINT'] + '?' + query,
                       headers={'X-IDENTITY-HEADER': os.environ['IDENTITY_HEADER']})
    with urlopen(identity, timeout=min(timeout, 5)) as response:
        token = json.load(response)['access_token']
    headers = {'Authorization': 'Bearer ' + token, 'x-ms-version': '2023-11-03',
               'x-ms-date': formatdate(usegmt=True)}
    if data is not None:
        headers.update({'x-ms-blob-type': 'BlockBlob', 'Content-Type': 'application/json',
                        'If-Match' if condition else 'If-None-Match': condition or '*'})
    url = os.environ['ROTATION_BLOB_URL']
    if name:
        url = url.rsplit('/', 1)[0] + '/market/' + name
        if name.endswith('.parquet') and data is not None:
            headers['Content-Type'] = 'application/octet-stream'
        if name.endswith('.gz') and data is not None:
            headers['Content-Type'] = 'application/gzip'
    request = Request(url, data=data, headers=headers,
                      method='GET' if data is None else 'PUT')
    return urlopen(request, timeout=timeout)


def read_snapshot():
    """Fetch the last complete history with its version for conditional updates."""
    with blob_request() as response:
        return json.load(response), response.headers['ETag']


def collect(previous, now):
    """Merge corrected daily values by trading date; never publish partial rankings."""
    boards = market.api('/api/market/flow/11', {})
    # 采掘 belongs to the old taxonomy, before 煤炭 and 石油石化 split out.
    names = {b['category']: b['name'] for b in boards if b['category'] != 'sw1_210000'}
    codes = sorted(names)
    if len(codes) != 31 or (previous and codes != previous['codes']):
        raise ValueError('Unexpected SW industry coverage')
    days = dict(previous['days']) if previous else {}
    count = 20 if days and (now.date() - date.fromisoformat(max(days))).days < 15 else 500

    def history(code):
        rows = market.sina_flow('ssl_bkzj_zjlrqs', page=1, num=count, sort='opendate',
                                asc=0, bankuai='11/' + code)
        values = {}
        for row in rows:
            day = date.fromisoformat(row['opendate'])
            if day > now.date() or (day == now.date() and now.hour < 16):
                continue
            change, net = float(row['avg_changeratio']), float(row['netamount'])
            if not (-1 <= change <= 1 and math.isfinite(net)):
                raise ValueError(f'Invalid values: {code} {day}')
            values[day.isoformat()] = [change, net]
        if len(values) < count - 2:
            raise ValueError(f'Short history: {code} {len(values)}')
        return values

    with ThreadPoolExecutor(3) as pool:
        series = list(pool.map(history, codes))
    dates = sorted(set.intersection(*(set(item) for item in series)))
    if len(dates) < count - 2 or any(sorted(item) != dates for item in series):
        raise ValueError('Incomplete trading dates')
    if days and dates[0] > max(days):
        raise ValueError('History gap, backfill required')
    for day in dates:
        days[day] = [item[day] for item in series]
    return {'codes': codes, 'names': [names[code] for code in codes],
            'days': {day: days[day] for day in sorted(days)}}


def refresh():
    """Backfill on first execution, then update a single JSON blob atomically."""
    try:
        previous, etag = read_snapshot()
    except HTTPError as error:
        if error.code != 404 or error.headers.get('x-ms-error-code') != 'BlobNotFound':
            raise
        previous, etag = None, None
    snapshot = collect(previous, datetime.now(CHINA))
    if snapshot != previous:
        payload = json.dumps(snapshot, ensure_ascii=False, separators=(',', ':'), allow_nan=False)
        with blob_request(payload.encode(), etag):
            pass
    print(len(snapshot['days']), 'trading days through', max(snapshot['days']))


if __name__ == '__main__':
    refresh()
