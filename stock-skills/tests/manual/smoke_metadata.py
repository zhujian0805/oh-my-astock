#!/usr/bin/env python3

import sys
import os
sys.path.append(os.path.join(os.path.dirname(__file__), '..', '..', 'skills', '_shared'))

from lib.fetchers.metadata_fetcher import MetadataFetcher
from lib.cache.cache_manager import CacheManager

cache_root = os.path.expanduser('~/.cache/stock')
cache_manager = CacheManager(cache_root)
metadata_fetcher = MetadataFetcher(cache_manager)

print("Testing MetadataFetcher.get_all_stock_names()...")
names_map = metadata_fetcher.get_all_stock_names(force_refresh=True)
print(f"Got {len(names_map)} stock names")

# Test a few specific codes
test_codes = ['600692', '605555', '603203', '000001']
for code in test_codes:
    name = names_map.get(code, 'NOT_FOUND')
    print(f"{code}: {name}")