---
name: dividend-yield-screen
description: Queries 东方财富 dividend distribution (分红配送) details and filters stocks by dividend yield, reporting period or upcoming ex-dividend dates. Use when the user asks for 高股息, 股息率筛选, 分红, 即将分红的股票, or dividend details of a stock.
---

# Dividend yield screen

Script: `stock_fhps_detail_em.py` (in this skill folder).

```bash
python skills/dividend-yield-screen/stock_fhps_detail_em.py -s 300073                       # latest dividend of one stock
python skills/dividend-yield-screen/stock_fhps_detail_em.py -s 300073 -f '>5'               # yield > 5%
python skills/dividend-yield-screen/stock_fhps_detail_em.py -s 300073 -p '2024|2025'        # report period regex
python skills/dividend-yield-screen/stock_fhps_detail_em.py -s '^60.*' -f '>3' -m 50        # SH main board, yield > 3%
python skills/dividend-yield-screen/stock_fhps_detail_em.py -a -f '>3' -m 20                # all stocks (max 20)
python skills/dividend-yield-screen/stock_fhps_detail_em.py -a -u 30 -m 50                  # ex-dividend within 30 days
python skills/dividend-yield-screen/stock_fhps_detail_em.py -a -f '>3' -o /tmp/div.csv      # save CSV
```

Options: `-s` codes or regex (comma separated), `-a` all, `-f` yield filter (`>5`, `<2`), `-p` period regex, `-u` upcoming days, `-m` max stocks (default 50), `-r` max rows (default 20), `-o` CSV path, `-w` workers (default 5), `--no-parallel`, `-d` debug.

Combine with `a-share-value-screen` to add yield to a value list.
