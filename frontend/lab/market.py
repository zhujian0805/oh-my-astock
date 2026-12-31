"""Read exchange reports for the standalone dashboard without a local DuckDB mirror."""

import html
import json
import math
import re
import ssl
import time
from concurrent.futures import ThreadPoolExecutor
from datetime import date, datetime, timedelta, timezone
from email.utils import parsedate_to_datetime
from functools import lru_cache
from pathlib import Path
from threading import Lock
from urllib.error import HTTPError, URLError
from urllib.parse import urlencode, urlsplit
from urllib.request import Request, urlopen

TLS = ssl.SSLContext(ssl.PROTOCOL_TLS_CLIENT)
TLS.load_default_certs()
if Path("/app/ca.pem").exists():
    TLS.load_verify_locations("/app/ca.pem")


class RateLimited(OSError):
    """A provider has asked this replica to pause requests."""

    def __init__(self, seconds):
        super().__init__('Market provider rate limited')
        self.seconds = seconds


def retry_seconds(value):
    """Parse either form of Retry-After, defaulting to a minute."""
    try:
        if value.isdigit():
            return max(1, int(value))
        return max(1, math.ceil(parsedate_to_datetime(value).timestamp() - time.time()))
    except (ValueError, TypeError, OverflowError, OSError):
        return 60


_cooldowns = {}
_cooldown_lock = Lock()


def fetch(url, params=None, referer=None, *, timeout=8, attempts=3, body=None):
    """Use a fresh outbound request; never forward browser cookies to providers."""
    if params:
        url += "?" + urlencode(params)
    headers = {"User-Agent": "Mozilla/5.0"}
    if referer:
        headers["Referer"] = referer
    host = urlsplit(url).hostname
    for attempt in range(attempts):
        with _cooldown_lock:
            remaining = _cooldowns.get(host, 0) - time.monotonic()
            if remaining > 0:
                raise RateLimited(math.ceil(remaining))
        try:
            with urlopen(
                Request(url, headers=headers, data=body), context=TLS, timeout=timeout
            ) as response:
                return response.read(3_000_000)
        except HTTPError as exc:
            if exc.code != 429:
                raise
            seconds = retry_seconds(exc.headers.get('Retry-After', '').strip())
            exc.close()
            with _cooldown_lock:
                now = time.monotonic()
                _cooldowns[host] = max(_cooldowns.get(host, 0), now + seconds)
                raise RateLimited(math.ceil(_cooldowns[host] - now)) from exc
        except (ConnectionError, URLError) as exc:
            if attempt == attempts - 1 or not isinstance(
                getattr(exc, "reason", exc), ConnectionError
            ):
                raise
            time.sleep(0.3 * (attempt + 1))


def today():
    """Return the trading calendar date in Shanghai."""
    return datetime.now(timezone(timedelta(hours=8))).date()


catalog_lock = Lock()


@lru_cache(maxsize=1)
def listings(day):
    """Cache one trading day's active stocks, sorted by code across provider pages."""

    def page(number):
        raw = fetch(
            "https://datacenter-web.eastmoney.com/api/data/v1/get",
            {
                "reportName": "RPT_F10_ORG_BASICINFO",
                "filter": '(LISTING_STATE="0")(SECURITY_TYPE="A股")',
                "columns": "SECURITY_CODE,SECURITY_NAME_ABBR",
                "sortColumns": "SECURITY_CODE",
                "sortTypes": "1",
                "pageSize": 500,
                "pageNumber": number,
            },
        )
        return json.loads(raw)["result"]

    first = page(1)
    with ThreadPoolExecutor(4) as workers:
        pages = [first, *workers.map(page, range(2, first["pages"] + 1))]
    if sum(len(p['data']) for p in pages) != first['count']:
        raise ValueError('Incomplete stock catalog')
    return [
        {"code": r["SECURITY_CODE"], "name": r["SECURITY_NAME_ABBR"]}
        for p in pages
        for r in p["data"]
    ]


def catalog(day, beijing=False):
    """Select a market from one shared listing snapshot."""
    pattern = r'(?:[48]\d{5}|92\d{4})' if beijing else r'[036]\d{5}'
    return [r for r in listings(day) if re.fullmatch(pattern, r['code'])]


def qq_daily(symbol, start="", end="", limit=250):
    """Fetch Tencent's daily bars and quote without a cross-origin browser request."""
    params = {"param": f"{symbol},day,{start},{end},{limit},qfq"}
    for host in ("ifzq.gtimg.cn", "web.ifzq.gtimg.cn"):
        try:
            payload = json.loads(fetch(f"https://{host}/appstock/app/fqkline/get", params,
                                       timeout=2, attempts=1))
            if isinstance(payload, dict) and payload.get("code") == 0:
                return payload
        except RateLimited:
            raise
        except (OSError, ValueError):
            if host == "web.ifzq.gtimg.cn":
                raise
    raise ValueError("Tencent daily quotes unavailable")


PROVIDER_ERRORS = (OSError, ValueError, KeyError, IndexError, TypeError, AttributeError, OverflowError)


def eastmoney_daily(symbol, start, end, limit):
    """Normalize forward-adjusted East Money candles into Tencent's lot-based format."""
    params = {
        'secid': f'{int(symbol.startswith("sh"))}.{symbol[2:]}',
        'klt': 101, 'fqt': 1, 'lmt': limit,
        'end': str(end).replace('-', '') or '20500101',
        'fields1': 'f1,f2,f3,f4,f5,f6', 'fields2': 'f51,f52,f53,f54,f55,f56,f57',
    }
    if start:
        params['beg'] = str(start).replace('-', '')
    data = json.loads(fetch('https://push2his.eastmoney.com/api/qt/stock/kline/get',
                            params, timeout=3, attempts=1))['data']
    if data['code'] != symbol[2:]:
        raise ValueError('Unexpected stock code')
    rows = [line.split(',')[:6] for line in data['klines'][-limit:]]
    item = {'qfqday': rows}
    if not start:
        # A candle is not a live tick. Leave the quote timestamp unset unless Sina supplied it.
        quote = [''] * 47
        quote[1], quote[2] = data['name'], symbol[2:]
        try:
            raw = fetch('https://hq.sinajs.cn/list=' + symbol, referer='https://finance.sina.com.cn/',
                        timeout=3, attempts=1).decode('gb18030')
            fields = raw.split('hq_str_' + symbol + '="')[1].split('"')[0].split(',')
            stamp = datetime.strptime(fields[30] + fields[31], '%Y-%m-%d%H:%M:%S')
            quote[6] = str(int(fields[8]) / 100)
            quote[3:6] = [fields[3], fields[2], fields[1]]
            quote[30] = stamp.strftime('%Y%m%d%H%M%S')
            quote[33:35] = fields[4:6]
        except PROVIDER_ERRORS:
            pass
        item['qt'] = {symbol: quote}
    return {'code': 0, 'data': {symbol: item}, 'source': 'eastmoney'}


def sina_daily(symbol, start, end, limit):
    """Normalize Sina daily prices with the factor effective on each trading date."""
    raw = fetch('https://quotes.sina.cn/cn/api/json_v2.php/CN_MarketDataService.getKLineData',
                {'symbol': symbol, 'scale': 240, 'ma': 'no', 'datalen': limit},
                timeout=6, attempts=1)
    bars = json.loads(raw)
    js = fetch(f'https://finance.sina.com.cn/realstock/company/{symbol}/qfq.js',
               timeout=6, attempts=1).decode('ascii')
    # The response is a JS assignment followed by a comment. Only parse JSON.
    payload, _ = json.JSONDecoder().raw_decode(js.split('=', 1)[1].lstrip())
    factors = sorted(((date.fromisoformat(r['d']).isoformat(), float(r['f']))
                      for r in payload['data']), reverse=True)
    if not factors or any(not math.isfinite(f) or f <= 0 for _, f in factors):
        raise ValueError('Invalid adjustment factors')
    rows = []
    for bar in bars:
        day = bar['day']
        if day < str(start) or (end and day > str(end)):
            continue
        factor = next((f for effective, f in factors if effective <= day), None)
        if factor is None:
            raise ValueError('Missing adjustment factor')
        prices = [round(float(bar[k]) / factor, 4) for k in ('open', 'close', 'high', 'low')]
        rows.append([day, *prices, float(bar['volume']) / 100])
    return {'code': 0, 'source': 'sina', 'data': {symbol: {'qfqday': rows}}}


def daily(symbol, start='', end='', limit=250, *, required_session=None):
    """Try compatible providers, retaining upstream Retry-After on exhaustion."""
    throttled = []
    # Tencent only supplies a single current candle for Beijing symbols.
    providers = (sina_daily, eastmoney_daily) if symbol.startswith('bj') else (qq_daily, eastmoney_daily)
    for provider in providers:
        try:
            # Tencent's explicitly dated window can lag its latest-session feed
            # after the close. Keep historical cutoffs and East Money bounds exact.
            latest = provider is qq_daily and required_session == end == today()
            payload = provider(symbol, start, '' if latest else end, limit)
            item = payload['data'][symbol]
            rows = item.get('qfqday', item.get('day'))
            if not isinstance(rows, list) or (not rows and not start):
                raise ValueError('Missing daily bars')
            if required_session and (not rows or rows[-1][0] != str(required_session)):
                raise ValueError('Provider has not published the required session')
            previous = ''
            for row in rows:
                if not isinstance(row, list) or len(row) < 6 or row[0] <= previous:
                    raise ValueError('Malformed daily bars')
                previous = date.fromisoformat(row[0]).isoformat()
                if not all(math.isfinite(float(v)) for v in row[1:6]) or float(row[5]) < 0:
                    raise ValueError('Invalid candle')
            return payload
        except RateLimited as exc:
            throttled.append(exc.seconds)
        except PROVIDER_ERRORS:
            continue
    if throttled:
        raise RateLimited(min(throttled))
    raise ValueError('Daily providers unavailable')


def history(code, start, end):
    """Fetch adjusted daily bars in provider-sized windows, newest first for StockChart."""
    symbol = ("sh" if code.startswith("6") else "sz") + code

    def chunk(first):
        last = min(end, first + timedelta(days=729))
        data = daily(symbol, first, last, 640)["data"]
        item = data.get(symbol, {}) if isinstance(data, dict) else {}
        return [
            r
            for r in item.get("qfqday", item.get("day", []))
            if str(first) <= r[0] <= str(last)
        ]

    starts = [start + timedelta(days=n) for n in range(0, (end - start).days + 1, 730)]
    with ThreadPoolExecutor(3) as workers:
        rows = [r for part in workers.map(chunk, starts) for r in part]
    return history_result(code, start, end, rows)


def history_result(code, start, end, candles):
    """Share the lot-to-share conversion across live and archived candles."""
    rows = [{'date': r[0], 'open_price': float(r[1]), 'close_price': float(r[2]),
             'high_price': float(r[3]), 'low_price': float(r[4]),
             'volume': round(float(r[5]) * 100)} for r in candles]
    return {
        "stock_code": code,
        "data": rows[::-1],
        "metadata": {
            "count": len(rows),
            "filtered": True,
            "date_range": {"start": str(start), "end": str(end)},
        },
    }


def shanghai(daily, day):
    """Read either the latest listed-company overview or a single trading session."""
    params = {"type": "inParams"}
    if daily:
        params.update(
            sqlId="COMMON_SSE_SJ_GPSJ_CJGK_MRGK_C",
            PRODUCT_CODE="01,02,03,11,17",
            SEARCH_DATE=day,
        )
        fields = {
            "PRODUCT_CODE": "类别",
            "LIST_NUM": "挂牌数",
            "TRADE_AMT": "成交额(亿)",
            "TRADE_VOL": "成交量(亿股)",
            "TOTAL_VALUE": "市值(亿)",
            "NEGO_VALUE": "流通市值(亿)",
            "TOTAL_TO_RATE": "换手率(%)",
            "NEGO_TO_RATE": "流通换手率(%)",
            "AVG_PE_RATE": "市盈率",
        }
    else:
        params.update(
            sqlId="COMMON_SSE_SJ_GPSJ_GPSJZM_TJSJ_L", PRODUCT_NAME="股票,主板,科创板"
        )
        fields = {
            "PRODUCT_NAME": "类别",
            "LIST_COM_NUM": "上市公司",
            "SECURITY_NUM": "上市股票",
            "TOTAL_VALUE": "总市值(亿)",
            "NEGO_VALUE": "流通市值(亿)",
            "AVG_PE_RATIO": "市盈率",
            "TOTAL_ISSUE_VOL": "总股本(亿股)",
            "NEGO_ISSUE_VOL": "流通股本(亿股)",
        }
    data = (
        json.loads(
            fetch(
                "https://query.sse.com.cn/commonQuery.do",
                params,
                "https://www.sse.com.cn/",
            )
        )["result"]
        or []
    )
    labels = {
        "01": "主板 A",
        "02": "主板 B",
        "03": "科创板",
        "11": "股票回购",
        "17": "股票合计",
    }
    rows = []
    for item in data:
        if daily and item["TRADE_DATE"] != day.replace("-", ""):
            continue
        if daily:
            item["PRODUCT_CODE"] = labels[item["PRODUCT_CODE"]]
        rows.append([item.get(field) for field in fields])
    return {
        "date": date.fromisoformat(data[0]["TRADE_DATE"]).isoformat() if rows else day,
        "columns": list(fields.values()),
        "rows": rows,
    }


def clean(text):
    """Keep report cells as plain text."""
    return html.unescape(re.sub("<[^>]*>", "", str(text or ""))).strip()


def shenzhen(area, period):
    """Read all pages of the security categories or monthly regional breakdown."""
    params = {
        "SHOWTYPE": "JSON",
        "CATALOGID": "1803_sczm",
        "TABKEY": "tab2" if area else "tab1",
        "DATETIME" if area else "txtQueryDate": period,
    }
    rows = []
    for page in range(1, 11):
        params["PAGENO"] = page
        result = json.loads(
            fetch("https://www.szse.cn/api/report/ShowReport/data", params)
        )[int(area)]
        meta = result["metadata"]
        fields = meta["cols"]
        if meta["subname"] != period:
            break
        rows.extend(
            [[clean(item.get(key)) for key in fields] for item in result["data"]]
        )
        if page >= meta["pagecount"]:
            break
    return {
        "date": period,
        "columns": [clean(v) for v in fields.values()],
        "rows": rows,
    }


def sectors(month):
    """Extract the monthly table, excluding the following year-to-date table."""
    base = "https://www.szse.cn/market/periodical/month/"
    index = fetch(base + "index.html").decode()
    reports = {
        m: f
        for f, m in re.findall(
            r"value:\s*'\./(t[0-9_]+\.html)',\s*text:\s*'([0-9-]+)'", index
        )
    }
    columns = [
        "行业",
        "交易日",
        "成交金额(元)",
        "金额占比(%)",
        "成交股数",
        "股数占比(%)",
        "成交笔数",
        "笔数占比(%)",
    ]
    if month not in reports:
        return {"date": month, "columns": columns, "rows": []}
    page = fetch(base + reports[month]).decode()
    match = re.search(
        r'<a [^>]*href="https?://docs\.static\.szse\.cn/www/market/periodical/month/(W\d+\.html)"[^>]*>股票行业成交数据',
        page,
    )
    if not match:
        raise ValueError("missing monthly report")
    raw = fetch("https://docs.static.szse.cn/www/market/periodical/month/" + match[1])
    table = raw.decode("gb18030").split("</table>")[0]
    rows = []
    for row in re.findall(r"<tr.*?>(.*?)</tr>", table, re.IGNORECASE | re.DOTALL):
        cells = [
            clean(c)
            for c in re.findall(r"<td.*?>(.*?)</td>", row, re.IGNORECASE | re.DOTALL)
        ]
        if len(cells) == 9:
            rows.append([cells[0], *cells[2:]])
    return {"date": month, "columns": columns, "rows": rows}


def overview(tool, month=None):
    """Adapt exchange tables to the existing /api/market response format."""
    now = today()
    if tool == "sse-summary":
        report = shanghai(False, "")
    elif tool in ("szse-area-summary", "szse-sector-summary"):
        period = (
            datetime.strptime(month, "%Y%m").date()
            if month
            else now.replace(day=1) - timedelta(days=1)
        )
        loader = (
            sectors
            if tool == "szse-sector-summary"
            else lambda key: shenzhen(True, key)
        )
        report = loader(period.strftime("%Y-%m"))
        if not month and not report["rows"]:
            prior = period.replace(day=1) - timedelta(days=1)
            report = loader(prior.strftime("%Y-%m"))
    elif tool in ("sse-daily-deals", "szse-summary", "security-categories"):
        # Use the exchange's last published session instead of guessing weekends/holidays.
        day = shanghai(False, "")["date"]
        report = (
            shanghai(True, day) if tool == "sse-daily-deals" else shenzhen(False, day)
        )
        if tool == "szse-summary":
            report["rows"] = [
                r for r in report["rows"] if "股" in r[0] or "创业板" in r[0]
            ]
    else:
        raise ValueError("Unknown report")
    rows = [
        dict(zip(report["columns"], values), 统计期=report["date"])
        for values in report["rows"]
    ]
    return {"data": rows, "count": len(rows)}


def sina_flow(method, **params):
    """Read one fixed Sina flow report, including GBK-encoded board names."""
    raw = fetch(
        "https://vip.stock.finance.sina.com.cn/quotes_service/api/json_v2.php/MoneyFlow." + method,
        params,
        "https://finance.sina.com.cn/",
    )
    rows = json.loads(raw.decode("gb18030"))
    if not isinstance(rows, list):
        raise TypeError("Invalid fund flow report")
    return rows


def limit_pool(day, side):
    endpoint, sort = {'up': ('getTopicZTPool', 'fbt:asc'),
                      'down': ('getTopicDTPool', 'fund:asc')}[side]
    payload = json.loads(fetch(
        'https://push2ex.eastmoney.com/' + endpoint,
        {'ut': '7eea3edcaed734bea9cbfc24409ed989', 'dpt': 'wz.ztzt',
         'Pageindex': 0, 'pagesize': 10000, 'sort': sort, 'date': day.replace('-', '')},
        timeout=4, attempts=1,
    ))
    data = payload['data']
    # qdate is the provider's current quote date, even when requesting a historical pool.
    pool = data['pool']
    if payload['rc'] != 0 or not isinstance(pool, list) or data['tc'] != len(pool):
        raise ValueError('Incomplete price-limit pool')
    symbols = set()
    for row in pool:
        code = row['c']
        if not re.fullmatch(r'\d{6}', code):
            raise ValueError('Invalid stock code in price-limit pool')
        market = 'bj' if code.startswith(('4', '8', '92')) else {0: 'sz', 1: 'sh'}[row['m']]
        symbols.add(market + code)
    if len(symbols) != len(pool):
        raise ValueError('Duplicate stock in price-limit pool')
    return symbols


def limit_returns(symbols, day):
    """Read dated Tencent percentage moves in batches; exclude stocks without a trade."""
    symbols = sorted(symbols)
    requested = set(symbols)
    stamp = day.replace('-', '')

    def quotes(batch):
        raw = fetch('https://qt.gtimg.cn/q=' + ','.join(batch), timeout=4, attempts=1)
        for symbol, quote in re.findall(r'v_([a-z]{2}\d{6})="([^"]*)"', raw.decode('gb18030')):
            fields = quote.split('~')
            if (symbol in requested and len(fields) > 32 and fields[30].startswith(stamp)
                    and float(fields[6] or 0) > 0 and fields[32]):
                value = float(fields[32])
                if math.isfinite(value):
                    yield symbol, value

    batches = [symbols[i:i + 60] for i in range(0, len(symbols), 60)]
    with ThreadPoolExecutor(4) as workers:
        return dict(pair for batch in workers.map(lambda group: list(quotes(group)), batches) for pair in batch)


@lru_cache(maxsize=8)
def limit_overview(minute):
    """Compare the last two actual sessions without treating holidays as trading days."""
    index = daily('sh000001', limit=5)['data']['sh000001']
    previous, current = (index.get('qfqday') or index['day'])[-2:]
    day, prior_day = current[0], previous[0]
    if not prior_day < day <= str(today()):
        raise ValueError('Invalid index sessions')

    with ThreadPoolExecutor(4) as workers:
        up = workers.submit(limit_pool, day, 'up')
        down = workers.submit(limit_pool, day, 'down')
        prior_up = workers.submit(limit_pool, prior_day, 'up')
        prior_down = workers.submit(limit_pool, prior_day, 'down')
        current_pools = {'up': up.result(), 'down': down.result()}
        prior_pools = {'up': prior_up.result(), 'down': prior_down.result()}

    def performance(pool, returns):
        samples = [returns[symbol] for symbol in pool if symbol in returns]
        return {'total': len(pool), 'sample': len(samples),
                'average': sum(samples) / len(samples) if samples else None,
                'rising': sum(value > 0 for value in samples),
                'falling': sum(value < 0 for value in samples)}

    # A follow-through quote outage must not hide the valid price-limit counts.
    try:
        returns = limit_returns(prior_pools['up'] | prior_pools['down'], day)
    except PROVIDER_ERRORS:
        returns = {}
    return {'date': day, 'previous_date': prior_day,
            'counts': {side: len(pool) for side, pool in current_pools.items()},
            'previous': {side: performance(pool, returns) for side, pool in prior_pools.items()}}


def api(path, query, *, stock_list=None):
    """Implement the app's read-only stock and market endpoints."""
    if path == '/api/market/limit-overview':
        return limit_overview(int(time.monotonic() // 60))
    if path == '/api/market/bse-stocks':
        return {'source': 'eastmoney', 'data': catalog(today(), True)}
    notice = re.fullmatch(r'/api/market/announcements/([036][0-9]{5})', path)
    if notice:
        code = notice[1]
        body = urlencode({'pageNum': 1, 'pageSize': 30, 'column': 'sse' if code[0] == '6' else 'szse',
                          'tabName': 'fulltext', 'searchkey': code, 'isHLtitle': 'false'}).encode()
        data = json.loads(fetch('https://www.cninfo.com.cn/new/hisAnnouncement/query',
                                referer='https://www.cninfo.com.cn/', body=body, timeout=5, attempts=1))
        return {'source': 'cninfo', 'data': [
            {'title': clean(row['announcementTitle']), 'timestamp': row['announcementTime'],
             'url': 'https://static.cninfo.com.cn/' + row['adjunctUrl']}
            for row in data['announcements'] or [] if row['secCode'] == code and row.get('adjunctUrl')
        ]}
    quote = re.fullmatch(r"/api/market/quote/((?:sh[056]|sz[039])[0-9]{5}|sz15[0-9]{4})", path)
    if quote:
        return daily(quote[1])
    board = re.fullmatch(r"/api/market/flow/(0|7|8|9|10|11|13)", path)
    if board or path == "/api/market/industry-flow":
        return sina_flow(
            "ssl_bkzj_bk", page=1, num=3000, sort="netamount", asc=0,
            fenlei=board[1] if board else 0,
        )
    series = re.fullmatch(r"/api/market/flow/((?:0|7|8|9|10|11|13)/[a-zA-Z0-9_]{1,32})", path)
    if series:
        return sina_flow(
            "ssl_bkzj_zjlrqs", page=1, num=60, sort="opendate", asc=0, bankuai=series[1]
        )
    trades = re.fullmatch(r"/api/market/flow/trades/([1-5])", path)
    if trades:
        return sina_flow(
            "ssl_bkzj_ssggzj", page=trades[1], num=3000, sort="symbol", asc=1,
            bankuai="", shichang="",
        )
    flow = re.fullmatch(r"/api/stock-flow/([036][0-9]{5})", path)
    if flow:
        code = flow[1]
        return json.loads(
            fetch(
                "https://push2his.eastmoney.com/api/qt/stock/fflow/daykline/get",
                {
                    "secid": f"{1 if code.startswith('6') else 0}.{code}",
                    "klt": "101",
                    "lmt": "120",
                    "fields1": "f1,f2,f3,f7",
                    "fields2": "f51,f52,f53,f54,f55,f56,f57",
                },
            )
        )
    if path == "/api/stocks":
        offset = max(0, int(query.get("offset", ["0"])[0]))
        limit = min(10000, max(1, int(query.get("limit", ["10000"])[0])))
        if stock_list is None:
            with catalog_lock:
                stock_list = catalog(today())
        rows = stock_list
        return {
            "data": rows[offset : offset + limit],
            "pagination": {
                "total": len(rows),
                "offset": offset,
                "limit": limit,
                "has_more": offset + limit < len(rows),
            },
        }
    match = re.fullmatch(r"/api/stocks/([036][0-9]{5})/historical", path)
    if match:
        start = date.fromisoformat(query["start_date"][0])
        end = min(today(), date.fromisoformat(query["end_date"][0]))
        if start.year < 1990 or start > end:
            raise ValueError("Invalid date range")
        return history(match[1], start, end)
    if path.startswith("/api/market/"):
        return overview(
            path.removeprefix("/api/market/"), query.get("month", [None])[0]
        )
    return None
