---
name: similar-stock-pattern
description: Finds stocks whose recent daily 涨跌幅 pattern is similar to a base stock using sliding-window Pearson correlation, optional DTW, KMeans, PCA or autoencoder. Use when the user asks for 走势相似的股票, similar stocks to 600938, or pattern matching.
---

# Similar stock pattern

Script: `find_similar_stock.py` (in this skill folder). Scans `~/.cache/stock/<CODE>/historical_*.json`.

```bash
python skills/similar-stock-pattern/find_similar_stock.py -b 600938                 # top 15, 30-day window
python skills/similar-stock-pattern/find_similar_stock.py -b 600938 -w 45 -n 30     # 45-day window, top 30
python skills/similar-stock-pattern/find_similar_stock.py -b 600938 --dtw           # add DTW distance (slower)
python skills/similar-stock-pattern/find_similar_stock.py -b 600938 --workers 0     # parallel, auto worker count
```

Options: `-b` base code, `-t` target codes, `-w` window days, `-n` top N, `--dtw`, `--dtw-method simple|fastdtw`, `--kmeans --n-clusters`, `--pca --n-components`, `--autoencoder --encoding-dim --epochs`, `--min-days`, `--workers`, `--cache-root`, `--debug`.

Ranking: highest correlation, then lower volatility, then lower DTW.

Requirements: `scikit-learn` (imported at startup; install it if missing: `pip install scikit-learn`) and a populated history cache.
