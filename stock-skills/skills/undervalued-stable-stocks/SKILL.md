---
name: undervalued-stable-stocks
description: Finds A-share stocks whose multi-year high is 2-3x the current price but whose recent volatility is low (fallen from peak yet stable). Use when the user asks for 低估稳定股, 从高点大幅回撤但波动小, 接近历史低点, or stocks near their 5-year lows.
---

# Undervalued stable stocks

Script: `find_undervalued_stable_stocks.py` (in this skill folder). Reads cached history under `~/.cache/stock/<CODE>/historical_*.json`. Full docs: `docs/undervalued_stable.md` (repo root).

```bash
python skills/undervalued-stable-stocks/find_undervalued_stable_stocks.py                      # defaults: 2-3x high ratio, <20% volatility, 252 days
python skills/undervalued-stable-stocks/find_undervalued_stable_stocks.py --top 30
python skills/undervalued-stable-stocks/find_undervalued_stable_stocks.py --high-ratio-min 2.5 --high-ratio-max 4 --volatility-max 15
python skills/undervalued-stable-stocks/find_undervalued_stable_stocks.py --years 5 --below-5y-low        # below ALL 5-year lows
python skills/undervalued-stable-stocks/find_undervalued_stable_stocks.py --near-min-low-pct 5 --output out.csv
```

Key options: `--high-ratio-min/max`, `--volatility-max`, `--period` (days), `--years`, `--high-ratio-years`, `--below-5y-low`, `--near-min-low-pct`, `--near-all-year-lows-pct`, `--near-any-year-low-pct`, `--historical-low`, `--top`, `--output CSV`, `--workers`, `--debug`.

Note: needs a populated cache (`~/.cache/stock`). If it is empty, fetch history first with the `stock-history-price` skill (`--all`).
