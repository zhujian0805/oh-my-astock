#!/usr/bin/env python3
"""
Test script for the refactored dividend fetcher with missing date fallback logic
"""

import sys
import os
# Add parent directory to Python path to import modules
parent_dir = os.path.join(os.path.dirname(__file__), '..')
sys.path.insert(0, parent_dir)

from lib.fetchers.dividend_fetcher import DividendFetcher
from lib.cache.cache_manager import CacheManager
import pandas as pd
import logging

# Setup logging
logging.basicConfig(level=logging.INFO, format='%(asctime)s - %(levelname)s - %(message)s')

def test_dividend_fetcher():
    """Test the refactored dividend fetcher"""
    
    # Initialize fetcher
    cache_manager = CacheManager('/tmp/stock_api_cache')
    fetcher = DividendFetcher(cache_manager, 3, 2)
    
    # Test with a few sample stocks
    test_stocks = ['000001', '300073', '600000']
    
    for symbol in test_stocks:
        print(f"\n{'='*60}")
        print(f"Testing stock: {symbol}")
        print(f"{'='*60}")
        
        try:
            # Get dividend detail
            result = fetcher.get_latest_dividend_detail(symbol)
            
            if result is not None and not result.empty:
                print(f"✅ Successfully retrieved dividend data for {symbol}")
                
                # Check for date columns
                date_columns = ['股权登记日', '除权除息日']
                available_dates = {}
                
                for date_col in date_columns:
                    if date_col in result.columns:
                        date_value = result[date_col].iloc[0]
                        available_dates[date_col] = date_value
                        
                        # Check if date is valid
                        if (pd.isna(date_value) or 
                            str(date_value).strip() == '' or 
                            str(date_value).strip() in ['-', '--', 'N/A', 'n/a', '待定', '未定', '暂未确定']):
                            print(f"⚠️  {date_col}: Missing or invalid ({date_value})")
                        else:
                            print(f"✅ {date_col}: {date_value}")
                
                # Show key columns
                key_columns = ['报告期', '现金分红-股息率', '股权登记日', '除权除息日']
                print(f"\nKey data:")
                for col in key_columns:
                    if col in result.columns:
                        value = result[col].iloc[0]
                        print(f"  {col}: {value}")
                
            else:
                print(f"❌ No dividend data found for {symbol}")
                
        except Exception as e:
            print(f"❌ Error testing {symbol}: {str(e)}")
            import traceback
            traceback.print_exc()

if __name__ == "__main__":
    test_dividend_fetcher()
