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


def fetch(url, params=None, referer=None):
    """Use a fresh outbound request; never forward browser cookies to providers."""
    if params:
        url += "?" + urlencode(params)
    headers = {"User-Agent": "Mozilla/5.0"}
    if referer:
        headers["Referer"] = referer
    host = urlsplit(url).hostname
    for attempt in range(3):
        with _cooldown_lock:
            remaining = _cooldowns.get(host, 0) - time.monotonic()
            if remaining > 0:
                raise RateLimited(math.ceil(remaining))
        try:
            with urlopen(
                Request(url, headers=headers), context=TLS, timeout=8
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
            if attempt == 2 or not isinstance(
                getattr(exc, "reason", exc), ConnectionError
            ):
                raise
            time.sleep(0.3 * (attempt + 1))


def today():
    """Return the trading calendar date in Shanghai."""
    return datetime.now(timezone(timedelta(hours=8))).date()


catalog_lock = Lock()


@lru_cache(maxsize=1)
def catalog(day):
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
    return [
        {"code": r["SECURITY_CODE"], "name": r["SECURITY_NAME_ABBR"]}
        for p in pages
        for r in p["data"]
        if re.fullmatch("[036][0-9]{5}", r["SECURITY_CODE"])
    ]


def qq_daily(symbol, start="", end="", limit=250):
    """Fetch Tencent's daily bars and quote without a cross-origin browser request."""
    params = {"param": f"{symbol},day,{start},{end},{limit},qfq"}
    for host in ("ifzq.gtimg.cn", "web.ifzq.gtimg.cn"):
        try:
            payload = json.loads(fetch(f"https://{host}/appstock/app/fqkline/get", params))
            if isinstance(payload, dict) and payload.get("code") == 0:
                return payload
        except RateLimited:
            raise
        except (OSError, ValueError):
            if host == "web.ifzq.gtimg.cn":
                raise
    raise ValueError("Tencent daily quotes unavailable")


def history(code, start, end):
    """Fetch adjusted daily bars in provider-sized windows, newest first for StockChart."""
    symbol = ("sh" if code.startswith("6") else "sz") + code

    def chunk(first):
        last = min(end, first + timedelta(days=729))
        data = qq_daily(symbol, first, last, 640)["data"]
        item = data.get(symbol, {}) if isinstance(data, dict) else {}
        return [
            {
                "date": r[0],
                "open_price": float(r[1]),
                "close_price": float(r[2]),
                "high_price": float(r[3]),
                "low_price": float(r[4]),
                "volume": round(float(r[5]) * 100),
            }
            for r in item.get("qfqday", item.get("day", []))
            if str(first) <= r[0] <= str(last)
        ]

    starts = [start + timedelta(days=n) for n in range(0, (end - start).days + 1, 730)]
    with ThreadPoolExecutor(3) as workers:
        rows = [r for part in workers.map(chunk, starts) for r in part]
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


def api(path, query):
    """Implement the app's read-only stock and market endpoints."""
    quote = re.fullmatch(r"/api/market/quote/((?:sh[056]|sz[039])[0-9]{5}|sz15[0-9]{4})", path)
    if quote:
        return qq_daily(quote[1])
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
        with catalog_lock:
            rows = catalog(today())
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
