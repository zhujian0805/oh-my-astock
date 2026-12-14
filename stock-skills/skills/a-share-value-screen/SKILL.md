---
name: a-share-value-screen
description: Screens A-share stocks for value (low valuation + high profitability) and ranks them by a composite score of implied ROE, PE and PB. Use when the user asks for A股最有价值的股票, 价值股 top N, 低估值高ROE选股, 价值选股, or a full list of value stocks.
---

# A-share value screen

Pulls live quotes from East Money (akshare `stock_zh_a_spot_em`) and ranks undervalued, profitable stocks.

## Criteria (defaults)

| Filter | Default |
|---|---|
| Market cap | > 300 亿 |
| Name | exclude ST / 退 |
| Dynamic PE | 0 < PE < 25 |
| PB | > 0 |
| Implied ROE (= PB ÷ PE × 100) | > 10% |

Score = 0.4 × ROE rank (high is better) + 0.3 × PE rank (low is better) + 0.3 × PB rank (low is better). Ranks are percentiles within the filtered set.

## Usage

```bash
python skills/a-share-value-screen/screen.py --top 30
python skills/a-share-value-screen/screen.py            # all matches (~230)
python skills/a-share-value-screen/screen.py --min-cap 500 --max-pe 15 --min-roe 12
python skills/a-share-value-screen/screen.py --csv /tmp/value.csv
```

Options: `--top N`, `--min-cap` (亿), `--max-pe`, `--min-roe` (%), `--csv PATH`.

The script sets `REQUESTS_CA_BUNDLE` / `SSL_CERT_FILE` to `/etc/ssl/certs/ca-certificates.crt` for the corporate proxy. Keep TLS verification on. The fetch takes up to a few minutes; run it in the background if needed.

## Output

Render a markdown table with columns: 排名, 代码, 名称, 现价, PE, PB, ROE%, 市值(亿), 年初至今%. Add the number of matched stocks.

## Caveats to always mention

- Cyclical stocks (aluminum, chemicals, nonferrous, shipping, memory chips) show low PE at peak profit; this can be a value trap.
- Implied ROE can be inflated for stocks with a one-off profit surge (e.g. memory/optical-module names, ROE > 60%); flag outliers and unusually large YTD moves (> +200%).
- Banks, insurers and brokers are closer to traditional value stocks.
- The data is a snapshot; it ignores dividend yield, cash flow, leverage and profit growth.
- This is a quantitative screen, not investment advice.

Offer follow-ups: add dividend yield, exclude cyclicals, group by industry, export CSV.

## Web page

`python skills/a-share-value-screen/build_page.py [OUT_DIR]` fetches fresh quotes and writes `OUT_DIR/index.html` (default `/tmp/stock-site`) from `page.tpl.html`, with an "更新时间" stamp in Beijing time. For testing, publishing and deployment, follow `skills/stock-site-deploy/SKILL.md`.
