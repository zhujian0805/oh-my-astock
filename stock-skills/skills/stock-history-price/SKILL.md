---
name: stock-history-price
description: Fetches and displays historical (and today's real-time) A-share price data from AKShare with caching, weekly or daily trend, rise/fall filters, and CSV/HTML/YAML output. Use when the user asks for 历史价格, 历史行情, 某只股票走势, or to fill the history cache for all stocks.
---

# Stock history price

Script: `history_price.py` (in this skill folder).

```bash
python skills/stock-history-price/history_price.py -s 600938                 # weekly aggregation
python skills/stock-history-price/history_price.py -s 600938 -t              # full daily trend
python skills/stock-history-price/history_price.py -s 600938 -u              # only rising days (涨跌幅 > 0)
python skills/stock-history-price/history_price.py -s 600938 -l              # only falling days
python skills/stock-history-price/history_price.py -s 600938 -b 20240101 -e 20241231
python skills/stock-history-price/history_price.py -s 600938 -c              # save CSV
python skills/stock-history-price/history_price.py -s 600938 -w              # save HTML table
python skills/stock-history-price/history_price.py -s 600938 -y              # YAML output
python skills/stock-history-price/history_price.py --all                     # all stocks (fills ~/.cache/stock)
```

Options: `-s` stock, `-b/--start-date`, `-e/--end-date` (YYYYMMDD), `-t/--full-trend`, `-u/--rise`, `-l/--fall`, `-c/--csv`, `-w/--html`, `-y/--yaml`, `-p/--path`, `-f/--force` (refresh cache), `-r/--retries`, `-d/--delay`, `-a/--all`, `-D/--debug`.

Behind a corporate proxy set `REQUESTS_CA_BUNDLE` and `SSL_CERT_FILE` to `/etc/ssl/certs/ca-certificates.crt`; keep TLS verification on.
