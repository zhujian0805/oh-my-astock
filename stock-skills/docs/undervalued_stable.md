# Find Undervalued Stable Stocks

## Overview

This script identifies stocks that are potentially undervalued but show stability, based on:

1. **Historical high is 2-3x current price** - Stock has fallen from its peak but might recover
2. **Low recent volatility (<20%)** - Price has been stable recently, showing less risk

## Usage

### Basic Usage
```bash
# Use default parameters (2-3x high ratio, <20% volatility, 1 year period)
python find_undervalued_stable_stocks.py

# Show top 30 results
python find_undervalued_stable_stocks.py --top 30

# Enable debug output
python find_undervalued_stable_stocks.py --debug
```

### Custom Criteria
```bash
# Find stocks with 2.5-4x historical high and <15% volatility
python find_undervalued_stable_stocks.py --high-ratio-min 2.5 --high-ratio-max 4.0 --volatility-max 15

# Use 6-month period (126 trading days) instead of 1 year
python find_undervalued_stable_stocks.py --period 126

# More strict criteria: 2-2.5x ratio, <10% volatility
python find_undervalued_stable_stocks.py --high-ratio-min 2.0 --high-ratio-max 2.5 --volatility-max 10
```

### Output Options
```bash
# Save results to CSV file
python find_undervalued_stable_stocks.py --output undervalued_stocks.csv

# Use more parallel workers for faster scanning
python find_undervalued_stable_stocks.py --workers 16 --top 50
```

## Parameters

| Parameter | Default | Description |
|-----------|---------|-------------|
| `--high-ratio-min` | 2.0 | Minimum ratio of historical high to current price |
| `--high-ratio-max` | 3.0 | Maximum ratio of historical high to current price |
| `--volatility-max` | 20.0 | Maximum volatility percentage in recent period |
| `--period` | 252 | Days to check for recent volatility (~1 year of trading days) |
| `--top` | 20 | Number of top matches to display |
| `--cache-root` | ~/.cache/stock | Cache root path for historical data |
| `--output` | - | Save results to CSV file (optional) |
| `--debug` | false | Enable verbose logging |
| `--workers` | 0 (auto) | Number of parallel workers for scanning |

## How It Works

### 1. Data Loading
- Reads cached historical JSON files from `~/.cache/stock/<code>/historical_*.json`
- Same data source as `find_similar_stock.py`

### 2. Analysis for Each Stock
```
For each stock:
  1. Load historical data
  2. Get current price (latest closing price)
  3. Find historical high (maximum of all-time high prices)
  4. Calculate high_ratio = historical_high / current_price
  5. Check if high_ratio is in range [2.0, 3.0]
  6. Get recent period prices (last 252 days)
  7. Calculate volatility = (std_dev / mean) * 100
  8. Check if volatility < 20%
  9. If both criteria met, add to results
```

### 3. Volatility Calculation
```python
volatility = (standard_deviation / mean_price) * 100
```
- Lower volatility = more stable price movement
- 20% means price typically varies within 20% of the average

### 4. Output
Results are sorted by:
1. High ratio (descending) - most undervalued first
2. Volatility (ascending) - most stable first

## Output Format

```
================================================================================
Undervalued Stable Stocks (低估稳定股票)
================================================================================
Criteria (条件):
  - Historical high ratio: 2.0x - 3.0x (历史高位比率)
  - Max volatility: 20.0% over ~252 days (最大波动率)
  - Total matches: 15 (总匹配数)
================================================================================

+--------+--------+----------+-----------+------------+-------------+-------------+--------------+--------+
| Rank   | Code   | Name     | Current   | Hist High  | High Ratio  | Volatility  | Avg Recent   | Days   |
| (排名)  | (代码)  | (名称)   | (当前价)   | (历史最高)  | (高位比)    | (波动率)     | (近期均价)    | (天数)  |
+========+========+==========+===========+============+=============+=============+==============+========+
| 1      | 600519 | 贵州茅台  | 1580.00   | 3500.00    | 2.22x       | 15.5%       | 1620.50      | 252    |
+--------+--------+----------+-----------+------------+-------------+-------------+--------------+--------+
```

## Example Scenarios

### Conservative Investor
```bash
# Very stable stocks with moderate undervaluation
python find_undervalued_stable_stocks.py \
  --high-ratio-min 2.0 --high-ratio-max 2.5 \
  --volatility-max 10 \
  --period 252 \
  --top 20
```

### Value Hunter
```bash
# More aggressive: higher undervaluation, accept more volatility
python find_undervalued_stable_stocks.py \
  --high-ratio-min 2.5 --high-ratio-max 4.0 \
  --volatility-max 30 \
  --period 126 \
  --top 50
```

### Export for Analysis
```bash
# Get comprehensive results and export to CSV
python find_undervalued_stable_stocks.py \
  --top 100 \
  --output undervalued_analysis.csv \
  --workers 16
```

## Performance

- Uses parallel processing (ThreadPoolExecutor) for fast scanning
- Default auto-detects CPU cores and uses `min(32, cpu_count + 4)` workers
- Typical scan of ~5000 stocks: 30-60 seconds (depending on CPU)
- Progress indicator shows every 500 stocks when not in debug mode

## Data Requirements

- Historical data must be cached in `~/.cache/stock/`
- Each stock needs `historical_*.json` with:
  - `日期` (Date)
  - `收盘` (Close price)
  - `最高` (High price)
- Stock names loaded from `stock_names_*.json` in cache root

## Investment Strategy

This script helps identify:
- **Value opportunities**: Stocks trading far below historical highs
- **Risk management**: Only stable stocks with low recent volatility
- **Potential recovery**: Stocks that fell but haven't been volatile recently

⚠️ **Important**: This is a screening tool only. Always perform thorough due diligence before investing!

## Related Scripts

- `find_similar_stock.py` - Find stocks with similar price movement patterns
- `stock_fhps_detail_em.py` - Analyze dividend distribution details
