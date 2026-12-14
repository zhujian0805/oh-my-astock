# Stock Analysis Utilities

This repository contains utilities for fetching and analyzing Chinese A‑share stock data from cached historical JSON files and real‑time sources.

## Key Scripts

### `levels.py` — A-share support and resistance (支撑位 / 压力位)
By default the command opens a standalone HTML report in your browser and prints its saved path. Use `--no-open` to save only, `--text` for terminal output, or `--json` for automation.
Enter one or more six-digit A-share codes or exact Chinese short names. The report shows open, high, low, close, change and volume, with an intraday snapshot when available. It explains each historical price zone using pivot dates and the price to watch for a closing breakout or breakdown.

```bash
python skills/stock-levels/levels.py 大有能源
python skills/stock-levels/levels.py 大有能源 广汇能源 兰石重装 科创50   # One comparison page
python skills/stock-levels/levels.py 600256 --json
```

Each instrument shows 左侧观察 (how the completed session behaved near historical support) next to 右侧观察 (breakout watch). 科创50 is quoted in index points.

### `history_price.py`
Fetch and display historical (and optionally today's real‑time) data for one or more stock codes.

Examples:
```bash
python skills/stock-history-price/history_price.py -s 600938          # Single stock
python skills/stock-history-price/history_price.py -s 600938,000651   # Comma separated
python skills/stock-history-price/history_price.py -s 600938|000651   # Pipe separated
python skills/stock-history-price/history_price.py -s 600938 -c       # Save CSV output
python skills/stock-history-price/history_price.py -s 600938 -t       # Show full daily trend
python skills/stock-history-price/history_price.py -s 600938 -u       # Only rising days
```

### `find_similar_stock.py`
Find stocks whose recent percentage change pattern (涨跌幅 sequence) is similar to a base stock. It scans cached historical files located at:

```
~/.cache/stock/<CODE>/historical_*.json
```

Similarity is evaluated using:
- Sliding window Pearson correlation (z‑scored) between the base window and every same‑length window in each target series.
- Optional DTW distance between the normalized recent windows (if `--dtw` is used).

Ranking: highest correlation first, then lower volatility, then lower DTW distance (if computed).

#### Usage
```bash
python skills/similar-stock-pattern/find_similar_stock.py -b 600938                 # Top 15 matches, 30‑day window
python skills/similar-stock-pattern/find_similar_stock.py -b 600938 -w 45 -n 30     # 45 day window, top 30
python skills/similar-stock-pattern/find_similar_stock.py -b 600938 --dtw           # Include DTW metric
python skills/similar-stock-pattern/find_similar_stock.py -b 600938 --workers 0     # Parallel auto worker count
python skills/similar-stock-pattern/find_similar_stock.py -b 600938 --workers 16    # Explicit workers
python skills/similar-stock-pattern/find_similar_stock.py -b 600938 --debug         # Verbose per‑file output
```

#### Important Flags
| Flag | Description |
|------|-------------|
| `-b / --base` | Base stock code to match. |
| `-w / --window` | Length of recent window in days (default 30). |
| `-n / --top` | Number of top matches to display (default 15). |
| `--dtw` | Compute DTW distance (slower). |
| `--dtw-method` | DTW method: 'simple' or 'fastdtw' (default simple). |
| `--kmeans` | Apply K-Means clustering. |
| `--n-clusters` | Number of clusters for K-Means (default 3). |
| `--pca` | Apply PCA dimensionality reduction. |
| `--n-components` | Number of components for PCA (default 2). |
| `--autoencoder` | Train autoencoder for anomaly detection. |
| `--encoding-dim` | Encoding dimension for autoencoder (default 32). |
| `--epochs` | Training epochs for autoencoder (default 50). |
| `--min-days` | Minimum days required in target (defaults to window). |
| `--workers` | Parallel workers (`0` = auto). |
| `--cache-root` | Override cache root (default `~/.cache/stock`). |
| `--debug` | Verbose scanning and file info. |

#### Output Columns
| Column | Meaning |
|--------|---------|
| 代码 | Stock code matched. |
| 名称 | Chinese stock name. |
| 相关性 | Max sliding correlation vs base window. |
| DTW | DTW distance (if enabled, lower is better). |
| `<window>日波动` | Std dev of recent window's 涨跌幅. |
| 重叠天数 | Days used in correlation (equals window length). |

## Installation
Create a virtual environment and install dependencies:
```bash
python -m venv .venv
source .venv/bin/activate
pip install -r skills/_shared/requirements.txt
```

## Cache Structure
Historical files are expected in per‑code directories, e.g.:
```
~/.cache/stock/002757/historical_<hash>.json
~/.cache/stock/001213/historical_<hash>.json
```
Each JSON file contains:
```json
{
  "timestamp": 1761201693.87,
  "data": {
    "type": "dataframe",
    "data": [
      {"日期": "2020-09-25 00:00:00", "开盘": 18.24, "收盘": 21.89, ... }
    ]
  }
}
```

## Extending Similarity
Potential enhancements:
- Add sector / industry filters before scoring.
- Introduce pattern distance on multi‑feature vectors (e.g. price + volume).
- Export results to CSV / JSON.
- Adjustable correlation threshold and volatility filters.

## Troubleshooting
- If `history_price.py` retries network calls: run with `--debug` to see source fallbacks.
- If a base code is missing: ensure its historical JSON exists under cache root.
- DTW slow: reduce window size or disable `--dtw`.

## License / Attribution
Internal tooling – no explicit license header included. Adjust as needed for distribution.


## Layout

```
skills/
  _shared/                    shared lib/, core/, strategy/, config.yaml, requirements.txt
  a-share-value-screen/       value screen (PE / PB / implied ROE)
  stock-price-query/          price.py
  stock-levels/               levels.py (daily support and resistance)
  stock-history-price/        history_price.py
  realtime-ticker/            ticker.py
  consecutive-rise-fall/      consecutive_rise_fall_analyze.py
  dividend-yield-screen/      stock_fhps_detail_em.py
  similar-stock-pattern/      find_similar_stock.py
  undervalued-stable-stocks/  find_undervalued_stable_stocks.py
  multi-strategy-evaluate/    evaluate.py
tests/                        pytest suite (tests/manual/ = network smoke scripts)
docs/  scripts/db/            extra docs, PostgreSQL loaders
```
