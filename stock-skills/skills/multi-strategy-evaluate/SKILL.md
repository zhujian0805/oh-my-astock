---
name: multi-strategy-evaluate
description: Evaluates stocks with technical strategies (EMA, RSI, MACD, KDJ, Volume, Moving Average, Support/Resistance, Bollinger Bands, Overnight Holding) and outputs Buy/Hold/Sell signals per strategy. Use when the user asks for 技术指标评估, 买卖信号, strategy evaluation, or signals for a stock or regex of stocks.
---

# Multi-strategy evaluate

Entry: `evaluate.py` (in this skill folder), backed by `skills/_shared/core/` (CLI, config, evaluator, strategy loader) and `skills/_shared/strategy/*.py`. Config: `skills/_shared/config.yaml`. Results are written to `./evaluation_results/` (relative to the working directory) as CSV (git-ignored).

```bash
python skills/multi-strategy-evaluate/evaluate.py -l                          # list strategies
python skills/multi-strategy-evaluate/evaluate.py -s 600938 -p                # evaluate one stock, print to console
python skills/multi-strategy-evaluate/evaluate.py -s '^60.*' -w 8 -p          # regex, 8 worker threads
python skills/multi-strategy-evaluate/evaluate.py -s 600938 -S RSIStrategy,MACDStrategy -p -o yaml
python skills/multi-strategy-evaluate/evaluate.py -s 600938 -c -f             # pre-warm cache / force refresh
```

Options: `-s` code or regex, `-w` workers, `-c/--warm-cache`, `-f/--force`, `-d/--debug`, `-p/--print`, `-o/--format table|yaml`, `-l/--list-strategies`, `-S/--strategies`, `-a/--max-data-age` (days, default 3), `-C/--config`.

Tests: `python tests/run_tests.py` (runs everything in `tests/`).
