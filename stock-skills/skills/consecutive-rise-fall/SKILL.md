---
name: consecutive-rise-fall
description: Analyzes stocks for consecutive-day growth streaks above a minimum rate (1-7 days). Use when the user asks for 连涨, 连续上涨, consecutive rising days, or streak analysis for one stock or all stocks.
---

# Consecutive rise / fall

Script: `consecutive_rise_fall_analyze.py` (in this skill folder).

```bash
python skills/consecutive-rise-fall/consecutive_rise_fall_analyze.py -s 600938                 # check 1-7 day streaks, default rate 8%
python skills/consecutive-rise-fall/consecutive_rise_fall_analyze.py -s 600938 -r 5 -d 3       # 3 consecutive days, >=5% growth
python skills/consecutive-rise-fall/consecutive_rise_fall_analyze.py --all -r 8                # all stocks
python skills/consecutive-rise-fall/consecutive_rise_fall_analyze.py --all --start-date 20240101 --end-date 20241231
```

Options: `-s` stock, `-r/--rate` min growth % (default 8.0), `-d/--days` streak length (default all 1-7), `--all`, `--start-date`, `--end-date` (YYYYMMDD), `--debug`.
