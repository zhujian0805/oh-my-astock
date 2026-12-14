#!/usr/bin/env python3

import sys
import os
sys.path.append(os.path.join(os.path.dirname(__file__), '..', '..', 'skills', '_shared'))

from lib.fetchers.realtime_fetcher import RealtimeFetcher
from lib.cache.cache_manager import CacheManager

cache_root = os.path.expanduser('~/.cache/stock')
cache_manager = CacheManager(cache_root)
realtime_fetcher = RealtimeFetcher(cache_manager)

print("Testing RealtimeFetcher.get_realtime_data()...")
stock_data = realtime_fetcher.get_realtime_data(force_refresh=True)

if stock_data is not None and not stock_data.empty:
    print(f"Got {len(stock_data)} stocks")
    print(f"Columns: {stock_data.columns.tolist()}")

    # Check first few rows
    print("\nFirst 5 rows:")
    for i in range(min(5, len(stock_data))):
        row = stock_data.iloc[i]
        code = row.get('代码', 'N/A')
        name = row.get('名称', 'N/A')
        print(f"Row {i}: code='{code}', name='{name}'")

    # Check if codes are prefixed
    sample_codes = stock_data['代码'].head(10).tolist()
    print(f"\nSample codes: {sample_codes}")
else:
    print("Failed to get stock data")