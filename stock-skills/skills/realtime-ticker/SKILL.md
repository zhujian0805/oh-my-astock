---
name: realtime-ticker
description: Real-time A-share price monitor with refresh interval, N-day trend, top stocks by volume, SSE market summary, industry boards, financial reports (业绩报表) and market statistics. Use when the user asks for 实时行情, 盯盘, 板块/行业数据, 业绩报表, or market-wide stats.
---

# Realtime ticker

Script: `ticker.py` (in this skill folder).

```bash
python skills/realtime-ticker/ticker.py 600938,600570           # watch specific stocks, refresh every 60s
python skills/realtime-ticker/ticker.py                         # top 10 stocks by volume
python skills/realtime-ticker/ticker.py -t 20 -d 30 -i 30       # top 20, 30-day trend, 30s interval
python skills/realtime-ticker/ticker.py -s                      # SSE market summary
python skills/realtime-ticker/ticker.py -I                      # industry boards
python skills/realtime-ticker/ticker.py -y 20250331             # 业绩报表 for a report date
python skills/realtime-ticker/ticker.py -S                      # market-wide statistics
python skills/realtime-ticker/ticker.py -r                      # only rising stocks   (-f: only falling)
python skills/realtime-ticker/ticker.py -v '>5'                 # dividend yield filter
```

Options: positional `stocks`, `-i` interval, `-d` days (1-360), `-t` top, `-o` only trend, `-F` full trend, `-R` force refresh, `-s`, `-I`, `-y [DATE]`, `-S`, `-r`, `-f`, `-Y` YAML, `-v` yield filter, `--debug`.

The monitor loops until Ctrl-C; for one-off output run it with a timeout or in the background.
