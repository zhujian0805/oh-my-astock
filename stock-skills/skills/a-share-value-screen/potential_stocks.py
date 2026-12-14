"""Build /potential-stocks/ from a fresh SH, SZ and BJ market snapshot after close."""

import argparse
from collections import Counter
from concurrent.futures import ThreadPoolExecutor
from datetime import datetime
from html import escape
import json
import math
from pathlib import Path
import statistics
import subprocess
import tempfile
from zoneinfo import ZoneInfo

import requests


BASE = 'sh600403'
SINA = 'https://vip.stock.finance.sina.com.cn/quotes_service/api/json_v2.php/Market_Center.'
WEIGHTS = {'cap': .20, 'price': .10, 'pb': .20, 'volatility': .25, 'turnover': .25}


def get_market():
    total = int(requests.get(SINA + 'getHQNodeStockCount', params={'node': 'hs_a'}, timeout=20).json())

    def page(number):
        params = dict(node='hs_a', page=number, num=100, sort='symbol', asc=1)
        response = requests.get(SINA + 'getHQNodeData', params=params, timeout=20)
        response.raise_for_status()
        data = response.json()
        if len(data) != min(100, total - (number - 1) * 100):
            raise ValueError(f'Incomplete market page {number}')
        return data

    with ThreadPoolExecutor(max_workers=5) as pool:
        rows = [r for batch in pool.map(page, range(1, math.ceil(total / 100) + 1)) for r in batch]
    markets = Counter(r['symbol'][:2] for r in rows)
    if len({r['symbol'] for r in rows}) != total or set(markets) != {'sh', 'sz', 'bj'}:
        raise ValueError('Incomplete SH/SZ/BJ universe')
    return rows, markets


def quote_fields(row):
    try:
        price, cap, pb, pe, amount = (float(row[k]) for k in ('trade', 'mktcap', 'pb', 'per', 'amount'))
    except (ValueError, TypeError):
        return None
    if not all(math.isfinite(x) for x in (price, cap, pb, pe, amount)) or min(price, cap, pb, amount) <= 0 or pe == 0:
        return None
    return dict(price=price, cap=cap / 10000, pb=pb, pe=pe)


def get_bars(row):
    symbol = row['symbol']
    url = f'https://proxy.finance.qq.com/ifzqgtimg/appstock/app/fqkline/get?param={symbol},day,,,61,qfq'
    # System curl uses the platform trust store (including enterprise CAs on macOS).
    raw = subprocess.check_output(['curl', '--fail', '--silent', '--show-error', '--location',
                                   '--retry', '2', '--max-time', '20', url])
    result = json.loads(raw)['data'][symbol]
    bars = result.get('qfqday') or result['day']
    dates = [b[0] for b in bars]
    if not dates or dates != sorted(set(dates)):
        raise ValueError(f'Invalid daily series for {symbol}')
    if abs(float(bars[-1][2]) - float(row['trade'])) > .011:
        raise ValueError(f'Quote and history close disagree for {symbol}')
    # Volume is quoted in shares on some boards and in rounded lots elsewhere.
    volume = float(bars[-1][5])
    if volume <= 0 or min(abs(volume * unit - int(row['volume'])) for unit in (1, 100)) > 100:
        raise ValueError(f'Quote and history volume disagree for {symbol}')
    return bars


def trading_profile(row, bars, ref_dates):
    if len(bars) < 21 or [b[0] for b in bars[-21:]] != ref_dates[-21:]:
        return None
    changes = [100 * (float(b[2]) / float(a[2]) - 1) for a, b in zip(bars, bars[1:])]
    volume_ratio = statistics.median(float(b[5]) for b in bars[-20:]) / float(bars[-1][5])
    full_window = len(bars) >= 61 and [b[0] for b in bars[-61:]] == ref_dates[-61:]
    return dict(volatility=statistics.pstdev(changes[-20:]),
                turnover=volume_ratio * float(row['turnoverratio']),
                extremes=sum(abs(x) >= 7 - 1e-9 for x in changes[-60:]) if full_window else None)


def screen():
    now = datetime.now(ZoneInfo('Asia/Shanghai'))
    if now.weekday() < 5 and 9 <= now.hour < 16:
        raise ValueError('Build after 16:00 Beijing time to use completed sessions')
    rows, markets = get_market()
    candidates = []
    usable = 0
    for row in rows:
        fields = quote_fields(row)
        if fields is None:
            continue
        usable += 1
        if row['symbol'] == BASE or (fields['pe'] < 0 and 60 <= fields['cap'] <= 220
                                     and 2.5 <= fields['price'] <= 10 and 2.3 <= fields['pb'] <= 9.5):
            candidates.append({**row, **fields})
    reference = next(r for r in candidates if r['symbol'] == BASE)
    with ThreadPoolExecutor(max_workers=5) as pool:
        history = dict(zip((r['symbol'] for r in candidates), pool.map(get_bars, candidates)))
    dates = [b[0] for b in history[BASE]]
    if len(dates) < 61 or dates[-1] > now.date().isoformat():
        raise ValueError('Invalid reference window')
    base = {**reference, **trading_profile(reference, history[BASE], dates)}
    if min(base[k] for k in WEIGHTS) <= 0:
        raise ValueError('Reference is not comparable')
    matches = []
    missing = 0
    for row in candidates:
        if row['symbol'] == BASE:
            continue
        profile = trading_profile(row, history[row['symbol']], dates)
        if profile is None:
            missing += 1
            continue
        r = {**row, **profile}
        if (.65 <= r['volatility'] / base['volatility'] <= 1.55
                and .5 <= r['turnover'] / base['turnover'] <= 2):
            distance = sum(w * abs(math.log(r[k] / base[k])) for k, w in WEIGHTS.items())
            matches.append((distance, r['symbol'], r))
    return base, [r for _, _, r in sorted(matches)], dict(
        date=dates[-1], start=dates[-20], total=len(rows), sh=markets['sh'], sz=markets['sz'],
        bj=markets['bj'], unusable=len(rows) - usable, candidates=len(candidates) - 1, missing=missing)


def table_row(rank, stock):
    code = stock['code']
    if len(code) != 6 or not code.isascii() or not code.isdigit():
        raise ValueError(f'Invalid stock code: {code}')
    name = escape(stock['name'])
    return (f'<tr><td>{rank}</td><th scope="row"><a href="https://gushitong.baidu.com/stock/ab-{code}">'
            f'{name} <small>{code}</small></a></th><td>{stock["price"]:.2f}</td><td>{stock["cap"]:.2f}</td>'
            f'<td>{stock["pb"]:.2f}</td><td>{stock["volatility"]:.2f}%</td><td>{stock["turnover"]:.2f}%</td>'
            f'<td>{stock["extremes"] if stock["extremes"] is not None else "—"}</td></tr>')


def build(output_dir):
    base, matches, summary = screen()
    values = {**summary, 'count': len(matches), 'base': table_row('基准', base),
              'rows': '\n'.join(table_row(i, r) for i, r in enumerate(matches, 1))}
    page = Path(__file__).with_name('potential-stocks.tpl.html').read_text(encoding='utf-8')
    for key, value in values.items():
        page = page.replace('{{' + key + '}}', str(value))
    if '{{' in page:
        raise ValueError('Unfilled template field')
    target = Path(output_dir) / 'potential-stocks'
    target.mkdir(parents=True, exist_ok=True)
    with tempfile.NamedTemporaryFile('w', encoding='utf-8', dir=target, delete=False) as f:
        f.write(page)
    Path(f.name).replace(target / 'index.html')
    print(f'{summary["date"]}: {summary["total"]} scanned, {len(matches)} matches; {target / "index.html"}')


if __name__ == '__main__':
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('output_dir', type=Path)
    build(parser.parse_args().output_dir)
