#!/usr/bin/env python3
"""A-share value screen: low valuation + high profitability.

Filters: market cap, no ST/delisted, 0 < PE < max_pe, implied ROE (PB/PE) > min_roe.
Score: 0.4*ROE rank + 0.3*PE rank (low is better) + 0.3*PB rank (low is better).
"""
import argparse
import os

os.environ.setdefault("REQUESTS_CA_BUNDLE", "/etc/ssl/certs/ca-certificates.crt")
os.environ.setdefault("SSL_CERT_FILE", "/etc/ssl/certs/ca-certificates.crt")

import akshare as ak  # noqa: E402
import pandas as pd  # noqa: E402


def screen(min_cap=300.0, max_pe=25.0, min_roe=10.0):
    df = ak.stock_zh_a_spot_em()
    d = df[
        (~df["名称"].str.contains("ST|退"))
        & (df["市盈率-动态"] > 0)
        & (df["市净率"] > 0)
        & (df["总市值"] > min_cap * 1e8)
    ].copy()
    d["ROE"] = d["市净率"] / d["市盈率-动态"] * 100
    d = d[(d["市盈率-动态"] < max_pe) & (d["ROE"] > min_roe)]

    def rank(col, asc):
        return d[col].rank(ascending=asc, pct=True)

    d["score"] = (
        0.4 * rank("ROE", True)
        + 0.3 * rank("市盈率-动态", False)
        + 0.3 * rank("市净率", False)
    )
    d["市值亿"] = (d["总市值"] / 1e8).round(0).astype(int)
    d = d.sort_values("score", ascending=False).reset_index(drop=True)
    d.index += 1
    return d.rename(
        columns={"市盈率-动态": "PE", "市净率": "PB", "年初至今涨跌幅": "YTD%"}
    )[["代码", "名称", "最新价", "PE", "PB", "ROE", "市值亿", "YTD%", "score"]]


def main():
    p = argparse.ArgumentParser(description=__doc__)
    p.add_argument("--top", type=int, default=0, help="only show top N (0 = all)")
    p.add_argument("--min-cap", type=float, default=300.0, help="min market cap, 亿")
    p.add_argument("--max-pe", type=float, default=25.0)
    p.add_argument("--min-roe", type=float, default=10.0, help="implied ROE %%")
    p.add_argument("--csv", help="also save the full result to this CSV path")
    a = p.parse_args()

    res = screen(a.min_cap, a.max_pe, a.min_roe)
    if a.csv:
        res.to_csv(a.csv, encoding="utf-8-sig")
    print(f"matched: {len(res)}")
    shown = res.head(a.top) if a.top else res
    print(shown.round(2).to_string())


if __name__ == "__main__":
    main()
