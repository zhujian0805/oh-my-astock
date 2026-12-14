---
name: stock-levels
description: Analyze one or more Chinese A-shares by code or exact Chinese name and explain each candidate level in one browser report. Use for 支撑位、压力位、突破、回踩、右侧确认 or support/resistance questions.
---

Run from the repository root:

The default command saves a standalone HTML report under `~/.cache/stock/<code>/` and opens it in the default browser. Use `--no-open` to save only, `--text` for terminal output, or `--json` for automation.

```bash
python skills/stock-levels/levels.py 大有能源
python skills/stock-levels/levels.py 大有能源 广汇能源 兰石重装 科创50
python skills/stock-levels/levels.py 600256 --json
```

Explain each displayed level: whether it came from swing highs or lows, the latest supporting pivot dates, and which edge to watch for a closing breakout or breakdown. Do not equate multiple pivots with confirmed retests. Multiple names or codes produce one page; if a name cannot be resolved, show it as unavailable instead of substituting an instrument.

Report the session date, adjusted open/high/low/close, change versus the previous close and volume. Before 15:00 Beijing time, show today's open/high/low/latest as a separate intraday snapshot if the source provides it; it never enters the level calculations. Describe the nearest candidate on each side, its distance to the close, and how many historical pivots contributed. A pivot is a high/low against three sessions on each side; like pivots within 1% of the group minimum form a zone. Counts describe pivot bars, not independent successful retests. A single pivot is a tentative level. If no qualifying pivot exists on one side, say so.

Compare the close with the previous five sessions' range and volume. Distinguish a close above resistance from a later successful retest; the tool does not automatically verify retests or predict reversals. Intraday snapshots do not auto-refresh.

For 左侧观察, use the historical support zone nearest the previous close (containing or below it), so the current close does not hide a breakdown. Compare the completed session's low and close with the zone: more than 2% above / within 2% above / touched / broke and reclaimed / closed below. Say when no historical support qualifies. These are observations, not a confirmed bottom or trade signal. 科创50 (000688) uses index points, not adjusted stock prices.
