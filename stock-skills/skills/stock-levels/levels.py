"""Report daily A-share support/resistance using completed, adjusted bars."""
import argparse
from html import escape
from datetime import datetime, timedelta, timezone
import json
from pathlib import Path
import re
import sys
from string import Template
import webbrowser

import numpy as np
import pandas as pd

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / '_shared'))
from lib.data_utils import normalize_column_names
from strategy.support_resistance_strategy import SupportResistanceStrategy


def resolve(stock):
    if stock == '科创50':
        return '000688'
    if re.fullmatch(r'[0-9]{6}', stock):
        return stock
    import requests
    response = requests.get('https://searchapi.eastmoney.com/api/suggest/get', timeout=10,
                            params={'input': stock, 'type': 14, 'count': 20})
    response.raise_for_status()
    table = response.json()['QuotationCodeTable']
    if table['Status'] != 0:
        raise ValueError(f"名称查询失败：{table.get('Message', '')}")
    codes = {row['Code'] for row in table['Data'] or [] if row['Name'] == stock
             and row['Classify'] == 'AStock' and re.fullmatch(r'[0-9]{6}', row['Code'])}
    if len(codes) != 1:
        raise ValueError(f'名称无唯一匹配：{stock}；请使用六位 A 股代码')
    return codes.pop()


def index_bars(code, start, end):
    import requests

    response = requests.get('https://push2his.eastmoney.com/api/qt/stock/kline/get', timeout=15,
                            params=dict(secid=f'1.{code}', klt=101, fqt=0, beg=start, end=end,
                                        fields1='f1,f2,f3', fields2='f51,f52,f53,f54,f55,f56'))
    response.raise_for_status()
    data = response.json().get('data') or {}
    if data.get('code') != code or data.get('name') != '科创50' or not data.get('klines'):
        raise ValueError('未取得科创50指数行情')
    return pd.DataFrame([row.split(',') for row in data['klines']],
                        columns=['date', 'open', 'close', 'high', 'low', 'volume'])


def left_watch(support, session_low, close):
    if support is None:
        return dict(status='无历史支撑参考', zone=None, low_gap_pct=None)
    low, high = support['low'], support['high']
    gap = (session_low - high) / high * 100
    if close < low:
        status = '收盘跌破支撑'
    elif session_low < low <= close:
        status = '盘中跌破后收回'
    elif session_low <= high:
        status = '触及支撑区'
    elif gap <= 2:
        status = '接近支撑'
    else:
        status = '尚未接近支撑'
    return dict(status=status, zone=support, low_gap_pct=round(gap, 2))


def analyze(raw, cutoff):
    frame = normalize_column_names(raw)
    cols = ['open', 'low', 'high', 'close', 'volume']
    if not {'date', *cols}.issubset(frame):
        raise ValueError('未取得完整日线行情')
    frame['date'] = pd.to_datetime(frame['date']).dt.date
    frame = frame.loc[frame.date <= cutoff].sort_values('date').drop_duplicates('date').tail(121).copy()
    frame[cols] = frame[cols].apply(pd.to_numeric, errors='raise')
    if len(frame) < 21:
        raise ValueError('至少需要 21 根已收盘日线')
    if (not np.isfinite(frame[cols]).all().all() or (frame.low <= 0).any()
            or not frame.close.between(frame.low, frame.high).all()
            or not frame.open.between(frame.low, frame.high).all() or (frame.volume < 0).any()):
        raise ValueError('行情包含无效价格或成交量')

    prior, last = frame.iloc[:-1], frame.iloc[-1]
    close = float(last.close)
    previous_close = float(prior.iloc[-1].close)
    strategy = SupportResistanceStrategy(prior, window_size=3, strength_threshold=1)

    def zones(pivots, support, reference=close):
        result = []
        for group in strategy.price_zones([price for _, price in pivots]):
            low, high = map(float, (group[0], group[-1]))
            if (support and low > reference) or (not support and high < reference):
                continue
            gap = max(low - reference, reference - high, 0) / reference * 100
            examples = [prior.iloc[i].date.isoformat() for i, price in pivots if low <= price <= high]
            result.append(dict(low=low, high=high, pivots=len(group), distance_pct=round(gap, 2),
                               examples=examples[-3:]))
        return sorted(result, key=lambda z: z['distance_pct'])[:3]

    recent = prior.tail(5)
    floor, ceiling = float(recent.low.min()), float(recent.high.max())
    status = ('收盘突破前5日高点，待回踩' if close > ceiling else
              '收盘跌破前5日低点' if close < floor else '收盘仍在前5日区间内')
    mean_volume = recent.volume.mean()
    left_zones = zones(strategy.support_pivots, True, previous_close)
    return dict(date=last.date.isoformat(), close=close, history_sessions=len(prior),
                daily=session_prices(last, previous_close),
                left_side=left_watch(left_zones[0] if left_zones else None, float(last.low), close),
                support=zones(strategy.support_pivots, True),
                resistance=zones(strategy.resistance_pivots, False),
                previous_5d_low=floor, previous_5d_high=ceiling, status=status,
                volume_vs_prior_5d=round(float(last.volume / mean_volume), 2) if mean_volume else None)


def session_prices(row, previous_close):
    result = {key: float(row[key]) for key in ('open', 'high', 'low', 'close', 'volume')}
    if (not all(np.isfinite(value) for value in result.values()) or result['volume'] < 0
            or not 0 < result['low'] <= min(result['open'], result['close'])
            or max(result['open'], result['close']) > result['high']):
        raise ValueError('无效的当日行情')
    result['change_pct'] = round((result['close'] / previous_close - 1) * 100, 2)
    return result


def price_panel(prices, *, intraday=False):
    cells = [('开盘', 'open'), ('最高', 'high'), ('最低', 'low'),
             ('最新' if intraday else '收盘', 'close'), ('涨跌幅', 'change_pct'), ('成交量（手）', 'volume')]
    result = []
    for label, key in cells:
        value = prices[key]
        text = f'{value:+.2f}%' if key == 'change_pct' else f'{value:,.0f}' if key == 'volume' else f'{value:.2f}'
        result.append(f'<div><dt>{label}</dt><dd>{text}</dd></div>')
    return '<dl class="prices">' + ''.join(result) + '</dl>'


def explain_zone(key, z, rank, unit='元'):
    dates = '、'.join(z['examples'])
    evidence = '仅一个拐点，证据有限。' if z['pivots'] == 1 else '多个拐点落在相近价位，不代表已确认。'
    if key == 'support':
        kind = '低点'
        watch = f"回落至此若止跌，可观察下一次低点是否抬高；收盘跌破 {z['low']:.2f} {unit}，则该支撑减弱。"
    else:
        kind = '高点'
        watch = f"反弹至此可能遇阻；收盘站上 {z['high']:.2f} {unit}是初步突破，之后回踩守住才更有说服力。"
    return f'第 {rank} 道：参考{kind}日期 {dates}。{evidence}{watch}'


def left_note(r, unit):
    left = r['left_side']
    zone = left['zone']
    if zone is None:
        return '历史窗口内没有位于前收盘价附近或下方的候选低点，不强行画支撑。'
    price = f"{zone['low']:.2f}" if zone['low'] == zone['high'] else f"{zone['low']:.2f}–{zone['high']:.2f}"
    return (f"以前收盘价选出的最近候选支撑：{price} {unit}。本日最低 {r['daily']['low']:.2f} {unit}，"
            f"相对支撑上沿 {left['low_gap_pct']:+.2f}%。接近或收回支撑并不确认见底。")


def render(r):
    unit, basis = ('点', '指数日线') if r.get('is_index') else ('元', '前复权日线')
    lines = [f"{r['stock']} | {r['date']} 收盘 {r['close']:.2f} {unit} | {basis}",
             f"左侧观察：{r['left_side']['status']}。{left_note(r, unit)}",
             f"前5日区间 {r['previous_5d_low']:.2f}～{r['previous_5d_high']:.2f}：{r['status']}",
             f"成交量 / 前5日均量：{r['volume_vs_prior_5d'] if r['volume_vs_prior_5d'] is not None else '无数据'}"]
    p = r['daily']
    lines.insert(1, f"开 {p['open']:.2f} | 高 {p['high']:.2f} | 低 {p['low']:.2f} | 涨跌 {p['change_pct']:+.2f}% | 成交量 {p['volume']:,.0f} 手")
    if 'intraday' in r:
        p = r['intraday']
        lines.insert(1, f"{p['date']} 盘中：开 {p['open']:.2f} | 高 {p['high']:.2f} | 低 {p['low']:.2f} | 最新 {p['close']:.2f} | 涨跌 {p['change_pct']:+.2f}%")
    for key, label in [('support', '候选支撑'), ('resistance', '候选压力')]:
        lines.append(f"{label}（前 {r['history_sessions']} 个交易日，由近到远）：")
        for rank, z in enumerate(r[key], 1):
            lines.append(f"  {z['low']:.2f}～{z['high']:.2f} {unit} | {z['pivots']} 个历史拐点 | 距收盘 {z['distance_pct']:.2f}%")
            lines.append(f'  {explain_zone(key, z, rank, unit)}')
        if not r[key]:
            lines.append('  窗口内无符合条件的历史拐点')
    lines.append('观察：收盘越过压力区上沿是初步突破，回踩守住才增强确认；收盘跌破支撑区下沿则支撑减弱。')
    return '\n'.join(lines)


def html_instrument(r, index):
    unit, basis = ('点', '指数点位') if r.get('is_index') else ('元', '前复权')

    def zone_rows(key):
        rows = []
        for rank, z in enumerate(r[key], 1):
            price = f"{z['low']:.2f}"
            if z['high'] != z['low']:
                price += f"–{z['high']:.2f}"
            rows.append(f"<tr><th scope='row'>{price}</th><td>{z['distance_pct']:.2f}%</td>"
                        f"<td>{z['pivots']}</td><td>{escape(explain_zone(key, z, rank, unit))}</td></tr>")
        return ''.join(rows) or '<tr><td colspan="4">窗口内无符合条件的历史拐点</td></tr>'

    template = Template(Path(__file__).with_name('instrument.tpl.html').read_text(encoding='utf-8'))
    intraday = r.get('intraday')
    snapshot = (f"<div class='quote'><strong>{escape(intraday['date'])} 盘中快照 · 非收盘</strong>"
                f"{price_panel(intraday, intraday=True)}</div>") if intraday else ''
    return template.substitute(
        title=escape(r['stock']), code=escape(r['code']), date=escape(r['date']),
        source=escape(r['source']), status=escape(r['status']), close=f"{r['close']:.2f}",
        floor=f"{r['previous_5d_low']:.2f}", ceiling=f"{r['previous_5d_high']:.2f}",
        volume='无数据' if r['volume_vs_prior_5d'] is None else f"{r['volume_vs_prior_5d']:.2f} 倍",
        sessions=r['history_sessions'], support=zone_rows('support'), resistance=zone_rows('resistance'),
        index=index, daily=price_panel(r['daily']), snapshot=snapshot, unit=unit, basis=basis,
        left_status=escape(r['left_side']['status']), left_detail=escape(left_note(r, unit)),
        market='上证科创板50成份指数' if r.get('is_index') else 'A 股日线研判')


def html_report(entries):
    template = Template(Path(__file__).with_name('report.tpl.html').read_text(encoding='utf-8'))
    links, panels = [], []
    for index, entry in enumerate(entries, 1):
        title = escape(entry['stock'])
        links.append(f'<a href="#stock-{index}">{title}</a>')
        if 'error' in entry:
            panels.append(f'<article class="unavailable" id="stock-{index}"><h2>{title}</h2>'
                          f'<p>未取得行情：{escape(entry["error"])}</p></article>')
        else:
            panels.append(html_instrument(entry, index))
    nav = '<nav aria-label="跳转到标的">' + ''.join(links) + '</nav>' if len(entries) > 1 else ''
    return template.substitute(title=escape(entries[0]['stock']) if len(entries) == 1 else '多标的对照',
                               nav=nav, panels=''.join(panels))


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('stock', nargs='+', help='一个或多个 A 股代码、中文简称或科创50，支持空格或逗号分隔')
    mode = parser.add_mutually_exclusive_group()
    mode.add_argument('--json', action='store_true', help='仅输出 JSON')
    mode.add_argument('--text', action='store_true', help='仅输出终端文本')
    mode.add_argument('--no-open', action='store_true', help='保存 HTML，不打开浏览器')
    args = parser.parse_args()
    stocks = list(dict.fromkeys(part for arg in args.stock for part in re.split(r'[\s,，、]+', arg) if part))
    if not stocks:
        parser.error('请提供至少一个标的')
    try:
        if sys.platform == 'win32' and sys.version_info >= (3, 10):
            import truststore
            truststore.inject_into_ssl()  # Include corporate CAs trusted by Windows.
        import akshare as ak
        now = datetime.now(timezone(timedelta(hours=8)))
        cutoff = now.date() if now.hour >= 15 else now.date() - timedelta(days=1)
    except Exception as exc:
        parser.exit(1, f'查询失败：{exc}\n')
    entries = []
    for stock in stocks:
        try:
            code = resolve(stock)
            start = (cutoff - timedelta(days=400)).strftime('%Y%m%d')
            end = now.strftime('%Y%m%d')
            is_index = code == '000688'
            bars = (index_bars(code, start, end) if is_index else
                    ak.stock_zh_a_hist(symbol=code, period='daily', adjust='qfq', start_date=start, end_date=end))
            entry = dict(stock='科创50' if is_index else stock, code=code, is_index=is_index,
                         source='东方财富' if is_index else '东方财富 / AKShare', **analyze(bars, cutoff))
            if cutoff < now.date():
                normalized = normalize_column_names(bars)
                dates = pd.to_datetime(normalized['date']).dt.date
                today = normalized.loc[dates == now.date()]
                if not today.empty:
                    try:
                        snapshot = session_prices(today.iloc[-1], entry['close'])
                        entry['intraday'] = dict(date=now.date().isoformat(), **snapshot)
                    except (ValueError, TypeError):
                        pass  # Keep the completed session if the provisional row is invalid.
            entries.append(entry)
        except Exception as exc:
            entries.append(dict(stock=stock, error=str(exc)))
    reports = [entry for entry in entries if 'error' not in entry]
    if not reports:
        errors = '\n'.join(f"{entry['stock']}：{entry['error']}" for entry in entries)
        parser.exit(1, f'查询失败：\n{errors}\n')
    if args.json or args.text:
        if args.json:
            print(json.dumps(entries[0] if len(entries) == 1 else entries, ensure_ascii=False, indent=2))
        else:
            print('\n\n'.join(f"{entry['stock']}：{entry['error']}" if 'error' in entry
                              else render(entry) for entry in entries))
        return
    root = Path.home() / '.cache' / 'stock'
    if len(entries) == 1:
        report = reports[0]
        path = root / report['code'] / f"levels-{report['date']}.html"
    else:
        path = root / 'levels-comparison.html'
    try:
        path.parent.mkdir(parents=True, exist_ok=True)
        path.write_text(html_report(entries), encoding='utf-8')
    except OSError as exc:
        parser.exit(1, f'无法保存报告：{exc}\n')
    print(f'HTML 报告：{path}')
    if not args.no_open:
        try:
            if webbrowser.open_new_tab(path.as_uri()):
                return
        except (webbrowser.Error, OSError):
            pass
        print('浏览器未能自动打开，请打开上面的文件。', file=sys.stderr)


if __name__ == '__main__':
    main()
