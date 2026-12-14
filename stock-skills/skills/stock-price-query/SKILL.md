---
name: stock-price-query
description: Queries and filters A-share price data by stock regex, date or date range, market cap, industry, dividend yield and price change, with CSV, YAML or browser HTML output. Use when the user asks to look up 价格, 按市值/行业/股息率/涨跌幅筛选股票, or show a result in the browser.
---

# Stock price query

Script: `price.py` (in this skill folder).

```bash
python skills/stock-price-query/price.py -s 600938                      # one stock
python skills/stock-price-query/price.py -s '600.*' -n 20               # regex, top 20 by price change
python skills/stock-price-query/price.py -d 2025-01-15                  # one date
python skills/stock-price-query/price.py -f 2025-01-01 -t 2025-03-31    # date range
python skills/stock-price-query/price.py -m '>1B' -i 银行               # market cap > 1B, industry 银行
python skills/stock-price-query/price.py -v '>5' -pc '>3'               # dividend yield > 5, change > 3% (filters AND together)
python skills/stock-price-query/price.py -s 600938 -w                   # display in browser (HTML)
python skills/stock-price-query/price.py -s 600938 -c                   # export CSV  (-y: YAML)
```

Options: `-s`, `-d`, `-f/--from-date`, `-t/--to-date`, `-w/--web`, `-c/--csv`, `-y/--yaml`, `-n/--top`, `-m/--market-cap`, `-i/--industry`, `-v/--dividend-yield`, `-pc/--price-change` (the filters can be repeated), `-u/--full-trend`, `-x/--force`, `-p/--path`, `-r/--retries`, `-l/--delay`, `-D/--debug`.

Overlaps with `stock-history-price` (history/cache) and `realtime-ticker` (live monitor); use this one for filtered cross-sectional queries.
