#!/usr/bin/env python
import os as _os, sys as _sys
_sys.path.insert(0, _os.path.join(_os.path.dirname(_os.path.abspath(__file__)), "..", "_shared"))

import argparse
import logging
import os
import datetime
import pandas as pd
import re  # Add import for regex support
import concurrent.futures  # Add import for parallel processing
import json  # Add import for JSON cache
import time  # Add import for cache timestamp
from multiprocessing import cpu_count  # For determining optimal number of workers

# ---------- NEW: ANSI colour constants ----------
RED   = "\033[91m"   # positive 涨跌幅
GREEN = "\033[92m"   # negative 涨跌幅
RESET = "\033[0m"
# ------------------------------------------------

# ---------- NEW: regex for stripping ANSI codes ----------
ANSI_RE = re.compile(r'\x1B\[[0-?]*[ -/]*[@-~]')
# ----------------------------------------------------------

from lib.stock_fetcher import StockFetcher
from lib.handler_factory import HandlerFactory
from lib.display_utils import display_price_trend
from lib.output_formatter import create_stock_formatter, display_table

def get_timestamp():
    return datetime.datetime.now().strftime("%Y-%m-%d-%H-%M")

def get_cache_path(symbol=None, data_type=None, start_date=None, end_date=None):
    """
    Generate a cache file path based on query parameters.
    """
    # Use the cache directory from config, expanded to ~/.cache/stock
    cache_dir = os.path.expanduser("~/.cache/stock")
    os.makedirs(cache_dir, exist_ok=True)

    if symbol:
        # Create subdirectory for each stock code
        stock_cache_dir = os.path.join(cache_dir, symbol)
        os.makedirs(stock_cache_dir, exist_ok=True)
        filename = ""
    else:
        stock_cache_dir = cache_dir
        filename = "all"

    if data_type:
        filename += f"_{data_type}" if filename else data_type

    if start_date:
        filename += f"_from_{start_date}"

    if end_date:
        filename += f"_to_{end_date}"

    filename += ".json"  # Use JSON instead of pickle
    return os.path.join(stock_cache_dir, filename)

def get_cached_data(symbol=None, data_type=None, start_date=None, end_date=None, max_age_hours=24):
    """
    Try to get data from cache.
    """
    cache_path = get_cache_path(symbol, data_type, start_date, end_date)

    if os.path.exists(cache_path):
        cache_time = datetime.datetime.fromtimestamp(os.path.getmtime(cache_path))
        now = datetime.datetime.now()
        age = now - cache_time

        if age.total_seconds() < max_age_hours * 3600:
            try:
                with open(cache_path, 'r', encoding='utf-8') as f:
                    cache_data = json.load(f)
                    # Reconstruct DataFrame if it was saved as dict
                    if isinstance(cache_data, dict) and 'data' in cache_data:
                        if cache_data.get('type') == 'dataframe':
                            return pd.DataFrame(cache_data['data'])
                        else:
                            return cache_data.get('data')
                    else:
                        # Legacy format or direct list/dict data
                        return pd.DataFrame(cache_data) if isinstance(cache_data, list) else cache_data
            except Exception as e:
                print(f"Warning: Failed to load cache: {e}")

    return None

def save_to_cache(df, symbol=None, data_type=None, start_date=None, end_date=None):
    """
    Save data to cache as JSON.
    """
    if df is None or (isinstance(df, pd.DataFrame) and df.empty):
        return

    cache_path = get_cache_path(symbol, data_type, start_date, end_date)

    try:
        # Handle DataFrame serialization
        if isinstance(df, pd.DataFrame):
            cache_data = {
                'timestamp': time.time(),
                'type': 'dataframe',
                'data': df.to_dict('records'),
                'columns': df.columns.tolist()
            }
        else:
            cache_data = {
                'timestamp': time.time(),
                'type': 'other',
                'data': df
            }

        with open(cache_path, 'w', encoding='utf-8') as f:
            json.dump(cache_data, f, ensure_ascii=False, indent=2, default=str)
    except Exception as e:
        print(f"Warning: Failed to save to cache: {e}")

def filter_invalid_data(df, debug=False):
    """
    Filter out rows with invalid numerical data.
    """
    if df is None or df.empty:
        return df
        
    # List of columns that should contain numerical data
    numerical_columns = ['现价', '涨跌幅', '开盘', '收盘', '最高', '最低', '成交量', '成交额']
    
    # Create a mask to keep track of valid rows - start with False
    valid_rows = pd.Series(False, index=df.index)
    
    # Count how many stocks have each column valid
    for col in numerical_columns:
        if col in df.columns:
            # Check if values can be converted to float
            try:
                # Use coerce to convert problematic values to NaN
                numeric_values = pd.to_numeric(df[col], errors='coerce')
                # Mark rows as valid if they have at least one valid numerical column
                valid_rows = valid_rows | numeric_values.notna()
                if debug:
                    print(f"Column {col}: {numeric_values.notna().sum()} valid values")
            except Exception as e:
                if debug:
                    print(f"Error processing column {col}: {e}")
                pass  # If the column doesn't exist or other error, continue
    
    # If no columns could be processed, keep all rows rather than returning empty
    if not valid_rows.any():
        print("Warning: No valid numerical data found, keeping all rows")
        return df
    
    # Apply the mask and return filtered dataframe
    filtered_df = df[valid_rows]
    
    # Log the number of filtered rows if any
    filtered_count = len(df) - len(filtered_df)
    if filtered_count > 0:
        print(f"Filtered out {filtered_count} rows with invalid numerical data")
        
        # Check if any requested stock codes would be filtered out
        if '代码' in df.columns and not filtered_df.empty:
            all_codes = set(df['代码'].astype(str))
            kept_codes = set(filtered_df['代码'].astype(str))
            filtered_codes = all_codes - kept_codes
            if filtered_codes:
                print(f"Warning: Filtered out these stock codes: {', '.join(sorted(filtered_codes))}")
                if debug:
                    # In debug mode, show more details about the filtered stocks
                    for code in sorted(filtered_codes):
                        filtered_row = df[df['代码'].astype(str) == code]
                        if not filtered_row.empty:
                            print(f"  Stock {code} data: {filtered_row.iloc[0].to_dict()}")
    
    return filtered_df

def fetch_with_cache(fetcher, symbol=None, data_type=None, start_date=None, end_date=None, debug=False):
    """
    Fetch data with caching.
    """
    # Check cache first
    cached_data = get_cached_data(symbol, data_type, start_date, end_date)
    if cached_data is not None:
        print(f"Using cached data for {symbol if symbol else 'all stocks'}")
        print("Cache hit: Data retrieved from cache.")
        return cached_data
    else:
        print("Cache miss: Fetching fresh data.")
    
    # Fetch fresh data
    df = fetcher.fetch(symbol=symbol, data_type=data_type, start_date=start_date, end_date=end_date)
    
    # Filter invalid data
    df = filter_invalid_data(df, debug=debug)
    
    # Save to cache
    save_to_cache(df, symbol, data_type, start_date, end_date)
    
    return df

def parse_arguments():
    """Parse command line arguments."""
    parser = argparse.ArgumentParser(description='Display stock data')
    parser.add_argument('-s', '--stock', type=str, nargs='?', help='Stock symbol to query (e.g., "600938"). Can use regex patterns (e.g., "600.*"). If not specified, shows all stocks')
    parser.add_argument('-d', '--date', type=str, help='Query price for specific date (YYYY-MM-DD)')
    parser.add_argument('-f', '--from-date', type=str, help='Start date for range query (YYYY-MM-DD)')
    parser.add_argument('-t', '--to-date', type=str, help='End date for range query (YYYY-MM-DD)')
    parser.add_argument('-w', '--web', action='store_true', help='Display in browser with HTML')
    parser.add_argument('-c', '--csv', action='store_true', help='Export to CSV file')
    parser.add_argument('-y', '--yaml', action='store_true', help='Display output in YAML format')
    parser.add_argument('-r', '--retries', type=int, default=3, help='Number of retries on timeout')
    parser.add_argument('-l', '--delay', type=int, default=10, help='Delay between retries in seconds')
    parser.add_argument('-p', '--path', type=str, default='stock_output', help='Output directory path')
    parser.add_argument('-u', '--full-trend', action='store_true', help='Display complete daily trend instead of weekly aggregation')
    parser.add_argument('-x', '--force', '--no-cache', action='store_true', help='Bypass cache and fetch fresh data', dest='force')
    parser.add_argument('-D', '--debug', action='store_true', help='Enable debug logging')
    parser.add_argument('-n', '--top', type=int, help='Show only top N rows based on price change')
    parser.add_argument('-m', '--market-cap', type=str, action='append', help='Filter by market cap (e.g., ">1B", "<500M"). Can specify multiple times for AND condition.')
    parser.add_argument('-i', '--industry', type=str, help='Filter by industry/sector (e.g., "银行", "科技")')
    parser.add_argument('-v', '--dividend-yield', type=str, action='append', help='Filter by dividend yield (e.g., ">5", "<2"). Can specify multiple times for AND condition.')
    parser.add_argument('-pc', '--price-change', type=str, action='append', help='Filter by price change percentage (e.g., ">3", "<-2"). Can specify multiple times for AND condition.')
    return parser.parse_args()

def validate_arguments(args):
    """Validate command line arguments."""
    if args.date and (args.from_date or args.to_date):
        raise ValueError("Cannot specify both single date and date range")
    return True

def setup_output_directory(args):
    """Set up the output directory structure."""
    cache_root = '/tmp/stock_api_cache'
    base_dir = (
        os.path.join(cache_root, 'stock_output')
        if args.path == 'stock_output'
        else os.path.join(args.path, 'stock_output')
    )
    output_dir = os.path.join(base_dir, args.stock if args.stock else 'all')
    return output_dir

def filter_stocks_by_regex(df, patterns):
    """
    Filter stocks by regex pattern matching on stock code or name.
    
    Args:
        df: DataFrame containing stock data
        patterns: Regex pattern string or list of patterns
    
    Returns:
        Filtered DataFrame
    """
    if not patterns:
        return df
        
    # Convert single pattern to list for uniform processing
    if isinstance(patterns, str):
        patterns = [patterns]
    
    # Create a mask that starts with all False
    final_matches = pd.Series(False, index=df.index)
    
    for pattern in patterns:
        try:
            # Check if pattern contains pipe symbol without other regex special characters
            # This likely indicates a list of stocks with OR logic
            if '|' in pattern and not any(special_char in pattern for special_char in '.*+?^${}()[]\\'):
                # Split by pipe and treat each component as a direct equality match
                codes = [code.strip() for code in pattern.split('|')]
                print(f"Detected pipe-separated stock codes: {codes}")
                
                # Match against stock codes
                if '代码' in df.columns:
                    for code in codes:
                        # Check for both exact matches and matches with prefix (e.g., "xx600938")
                        exact_matches = df['代码'].astype(str) == code
                        prefix_matches = df['代码'].astype(str).str.endswith(code) & (df['代码'].astype(str).str.len() > len(code))
                        combined_matches = exact_matches | prefix_matches
                        final_matches = final_matches | combined_matches
                        print(f"  - Matches for code '{code}': {combined_matches.sum()} stocks (exact: {exact_matches.sum()}, prefixed: {prefix_matches.sum()})")
            
            # Check if pattern contains comma without other regex special characters
            # Some users might use commas even after splitting in fetch_stock_data
            elif ',' in pattern and not any(special_char in pattern for special_char in '.*+?^${}()[]\\|'):
                # Split by comma and treat each component as a direct equality match
                codes = [code.strip() for code in pattern.split(',')]
                print(f"Detected comma-separated stock codes: {codes}")
                
                # Match against stock codes
                if '代码' in df.columns:
                    for code in codes:
                        # Check for both exact matches and matches with prefix (e.g., "xx600938")
                        exact_matches = df['代码'].astype(str) == code
                        prefix_matches = df['代码'].astype(str).str.endswith(code) & (df['代码'].astype(str).str.len() > len(code))
                        combined_matches = exact_matches | prefix_matches
                        final_matches = final_matches | combined_matches
                        print(f"  - Matches for code '{code}': {combined_matches.sum()} stocks (exact: {exact_matches.sum()}, prefixed: {prefix_matches.sum()})")
            
            else:
                # Regular regex pattern
                regex = re.compile(pattern)
                
                # Try to match against '代码' (stock code) column
                if '代码' in df.columns:
                    code_matches = df['代码'].astype(str).str.match(regex)
                else:
                    code_matches = pd.Series(False, index=df.index)
                    
                # Try to match against '名称' (stock name) column
                if '名称' in df.columns:
                    name_matches = df['名称'].astype(str).str.match(regex)
                else:
                    name_matches = pd.Series(False, index=df.index)
                    
                # Combine matches for this pattern
                pattern_matches = code_matches | name_matches
                
                # Add to final matches (OR operation between patterns)
                final_matches = final_matches | pattern_matches
                
                print(f"Applied regex filter '{pattern}' - {pattern_matches.sum()} additional stocks matching")
                
        except re.error as e:
            print(f"Warning: Invalid regex pattern '{pattern}': {e}")
    
    # Apply the combined filter
    filtered_df = df[final_matches]
    print(f"Total stocks after filtering: {len(filtered_df)}")
    return filtered_df

def fetch_stock_data(args, fetcher):
    """Fetch stock data based on arguments."""
    # Determine whether to use cache or not
    if args.force:
        fetch_func = lambda **kwargs: fetcher.fetch(force_refresh=True, **kwargs)
    else:
        fetch_func = lambda **kwargs: fetch_with_cache(fetcher, debug=args.debug, **kwargs)
    
    # Split stock parameter by comma if provided
    stock_codes = []
    has_regex_pattern = False
    
    if args.stock:
        # First check if pipe character is present (and not as part of regex)
        if '|' in args.stock and not any(special_char in args.stock for special_char in '.*+?^${}()[]\\'):
            # Split by pipe and strip whitespace
            stock_codes = [code.strip() for code in args.stock.split('|')]
            print(f"Detected pipe-separated stock codes: {stock_codes}")
        # Then check if comma is present (and not part of regex)
        elif ',' in args.stock and not any(special_char in args.stock for special_char in '.*+?^${}()[]\\'):
            # Split by comma and strip whitespace
            stock_codes = [code.strip() for code in args.stock.split(',')]
            print(f"Detected comma-separated stock codes: {stock_codes}")
        else:
            # Single stock code
            stock_codes = [args.stock.strip()]
            print(f"Processing single stock code: {args.stock}")
        
        # Check if any code contains regex special characters
        has_regex_pattern = any(re.search(r'[.*+?^${}()|[\]\\]', code) for code in stock_codes)
        if has_regex_pattern:
            print("Detected regex pattern in stock codes")
    
    if args.date:
        print("Warning: Date-specific queries are not supported - fetching current data instead")
        # Always fetch all data if we have a regex pattern or multiple stocks
        if has_regex_pattern or len(stock_codes) > 1:
            print(f"Fetching all stocks to filter by specified codes: {args.stock}")
            df = fetch_func(symbol=None)  # Fetch all stocks with explicit None
        else:
            df = fetch_func(symbol=args.stock)
    elif args.from_date or args.to_date:
        print("Warning: Date range queries are not supported - fetching current data instead")
        # Always fetch all data if we have a regex pattern or multiple stocks
        if has_regex_pattern or len(stock_codes) > 1:
            print(f"Fetching all stocks to filter by specified codes: {args.stock}")
            df = fetch_func(symbol=None)  # Fetch all stocks with explicit None
        else:
            df = fetch_func(symbol=args.stock)
    else:
        # Current price query for immediate display
        # Always fetch all data if we have a regex pattern or multiple stocks
        if has_regex_pattern or len(stock_codes) > 1:
            print(f"Fetching all stocks to filter by specified codes: {args.stock}")
            df = fetch_func(symbol=None)  # Fetch all stocks with explicit None
        else:
            df = fetch_func(symbol=args.stock)
    
    # Apply filtering if multiple codes or regex patterns are provided
    if args.stock and (has_regex_pattern or len(stock_codes) > 1) and not df.empty:
        df = filter_stocks_by_regex(df, stock_codes)
    
    return df

def parse_value_filter(value_str):
    """
    Parse filter string like '>1B', '<500M', '>5' into operator and numeric value.
    
    Args:
        value_str (str): Filter string in format [operator][value][unit]
                        where operator can be >, <, >=, <=, =
                        and unit can be B, M, K (optional)
    
    Returns:
        tuple: (operator_function, numeric_value) or (None, None) if parsing fails
    
    Examples:
        ">1B" returns a function that checks if x > 1,000,000,000
        "<=500M" returns a function that checks if x <= 500,000,000
    """
    if not value_str:
        return None, None
        
    # Strip whitespace
    value_str = value_str.strip()
        
    # Extract operator and value - check longer operators first
    if value_str.startswith('>='):
        op = lambda x, y: x >= y
        value_str = value_str[2:].strip()
    elif value_str.startswith('<='):
        op = lambda x, y: x <= y
        value_str = value_str[2:].strip()
    elif value_str.startswith('>'):
        op = lambda x, y: x > y
        value_str = value_str[1:].strip()
    elif value_str.startswith('<'):
        op = lambda x, y: x < y
        value_str = value_str[1:].strip()
    elif value_str.startswith('='):
        op = lambda x, y: x == y
        value_str = value_str[1:].strip()
    else:
        # Default to equality if no operator specified
        op = lambda x, y: x == y
    
    try:
        # Check if value has a unit suffix
        if value_str.endswith('B'):
            multiplier = 1_000_000_000
            value = float(value_str[:-1])
        elif value_str.endswith('M'):
            multiplier = 1_000_000
            value = float(value_str[:-1])
        elif value_str.endswith('K'):
            multiplier = 1_000
            value = float(value_str[:-1])
        else:
            # No unit specified, assume raw value
            multiplier = 1
            value = float(value_str)
        
        return op, value * multiplier
    except ValueError as e:
        print(f"Warning: Could not parse filter value '{value_str}': {e}")
        return None, None

def apply_column_filter(df, column_name, filters, value_converter=None):
    """
    Apply filters to a DataFrame column.
    
    Args:
        df (DataFrame): DataFrame to filter
        column_name (str): Column name to apply filters to
        filters (list): List of filter strings
        value_converter (function, optional): Function to convert column values
    
    Returns:
        DataFrame: Filtered DataFrame
    """
    if not filters or column_name not in df.columns:
        return df
        
    try:
        # Convert column to numeric if needed and not already done
        original_count = len(df)
        print(f"Before {column_name} filter: {original_count} stocks")
        
        if value_converter:
            # Create a temporary column for filtering to avoid modifying original data
            temp_col_name = f"_temp_{column_name}"
            
            # Deep copy the column to avoid modifying original
            df[temp_col_name] = df[column_name].copy()
            
            # Convert values, handling each row individually to prevent losing data
            converted_values = []
            for value in df[temp_col_name].values:
                try:
                    if isinstance(value, str):
                        # Handle percentage format (e.g. "+5.2%", "-3.1%")
                        clean_value = value.replace('%', '').replace('+', '')
                        converted_values.append(float(clean_value))
                    elif pd.isna(value):
                        # Keep NaN as NaN
                        converted_values.append(float('nan'))
                    else:
                        # Try direct conversion
                        converted_values.append(float(value))
                except (ValueError, TypeError):
                    # If conversion fails, use NaN to keep the row
                    print(f"Warning: Could not convert value '{value}' in {column_name} to numeric")
                    converted_values.append(float('nan'))
            
            # Update the temporary column
            df[temp_col_name] = converted_values
            
            # Apply each filter sequentially (AND condition)
            for filter_str in filters:
                op, value = parse_value_filter(filter_str)
                if op and value is not None:
                    # Apply the filter but handle NaN values
                    before_count = len(df)
                    # Don't filter out NaN values unless explicitly filtering for them
                    mask = df[temp_col_name].apply(lambda x: op(x, value) if not pd.isna(x) else False)
                    df = df[mask]
                    print(f"Applied filter: {column_name} {filter_str} - {before_count} → {len(df)} stocks")
            
            # Clean up temporary column
            df = df.drop(temp_col_name, axis=1)
        else:
            # Apply each filter sequentially (AND condition)
            for filter_str in filters:
                op, value = parse_value_filter(filter_str)
                if op and value is not None:
                    # Apply the filter
                    before_count = len(df)
                    df = df[op(df[column_name], value)]
                    print(f"Applied filter: {column_name} {filter_str} - {before_count} → {len(df)} stocks")
        
        filtered_out = original_count - len(df)
        print(f"Filtered out {filtered_out} stocks based on {column_name} criteria")
        
    except Exception as e:
        print(f"Warning: Could not apply {column_name} filter: {e}")
        print(f"Continuing with unfiltered data for {column_name}")
    
    return df

def sort_and_limit_data(df, args, indicators_cache=None):
    """Sort data by price change and limit to top N if requested."""
    # Apply market cap filters if specified
    if args.market_cap and '总市值' in df.columns:
        df = apply_column_filter(
            df, 
            '总市值', 
            args.market_cap,
            value_converter=lambda x: pd.to_numeric(x, errors='coerce')
        )
    
    # Apply price change filters if specified
    if args.price_change and '涨跌幅' in df.columns:
        df = apply_column_filter(
            df, 
            '涨跌幅', 
            args.price_change,
            value_converter=lambda x: x.astype(str).str.replace('%', '').str.replace('+', '').astype(float)
        )
    
    # Apply dividend yield filters if specified
    if args.dividend_yield and not df.empty:
        try:
            # Check if indicators_cache is available
            if indicators_cache is None:
                print("Warning: Indicators cache is not available. Dividend yield filtering may not work correctly.")
                indicators_cache = {}
                
            # Create a temporary column for dividend yield
            df['_temp_dividend_yield'] = 0.0
            
            # Populate dividend yield from indicators_cache
            for idx, row in df.iterrows():
                stock_code = row.get('代码', '')
                if stock_code in indicators_cache:
                    indicator_data = indicators_cache[stock_code]
                    if isinstance(indicator_data, dict) and '股息率' in indicator_data:
                        try:
                            # Get dividend yield and convert to numeric value
                            dv_value = indicator_data['股息率']
                            # Handle percentage values (e.g., "5.2%")
                            if isinstance(dv_value, str) and '%' in dv_value:
                                dv_value = dv_value.replace('%', '')
                            df.at[idx, '_temp_dividend_yield'] = float(dv_value)
                        except (ValueError, TypeError):
                            # Keep default 0.0 if conversion fails
                            pass
            
            # Apply each dividend yield filter sequentially (AND condition)
            for dv_filter in args.dividend_yield:
                op, value = parse_value_filter(dv_filter)
                if op and value:
                    # Apply the filter
                    df = df[op(df['_temp_dividend_yield'], value)]
                    print(f"Applied filter: dividend yield {dv_filter} - {len(df)} stocks remaining")
            
            # Remove the temporary column
            df = df.drop('_temp_dividend_yield', axis=1)
            
            print(f"Final result after dividend yield filters: {len(df)} stocks")
        except Exception as e:
            print(f"Warning: Could not apply dividend yield filter: {e}")
    
    if args.top and '涨跌幅' in df.columns and not args.stock:
        try:
            # Sort by price change in descending order
            df = df.sort_values(by='涨跌幅', ascending=False)
            # Limit to top N rows
            df = df.head(args.top)
            print(f"Showing top {min(args.top, len(df))} stocks by price change")
        except Exception as e:
            print(f"Warning: Could not sort by price change: {e}")
    
    return df

# ---- modified helper -------------------------------------------------
def fetch_stock_info(stock_code, fetcher, stock_info_cache, force_refresh=False):
    """Fetch stock information for a specific stock code."""
    # Check if already in memory cache
    if not force_refresh and stock_code in stock_info_cache:
        return
        
    try:
        # StockFetcher.get_stock_info now has its own memory cache
        stock_info = fetcher.get_stock_info(stock_code, force_refresh=force_refresh)
        if stock_info:
            stock_info_cache[stock_code] = stock_info
    except Exception as e:
        print(f"Warning: Could not fetch stock info for {stock_code}: {e}")
        # Create an empty entry to prevent retries
        stock_info_cache[stock_code] = stock_info_cache.get(stock_code, {})

def fetch_stock_indicators(stock_code, fetcher, indicators_cache, force_refresh=False):
    """Fetch stock indicators for a specific stock code."""
    # Check if already in memory cache
    if not force_refresh and stock_code in indicators_cache:
        return
        
    try:
        # StockFetcher.get_stock_indicators now has its own memory cache
        indicators = fetcher.get_stock_indicators(stock_code, force_refresh=force_refresh)
        
        # Check if indicators exist and is not empty
        if indicators is not None and (not hasattr(indicators, 'empty') or not indicators.empty):
            # Convert item-value format to dictionary if needed
            if isinstance(indicators, pd.DataFrame) and 'item' in indicators.columns and 'value' in indicators.columns:
                # Convert item-value pair format to dictionary for easier access
                indicator_dict = {}
                for _, row in indicators.iterrows():
                    indicator_dict[row['item']] = row['value']
                indicators = indicator_dict
            
            # Handle missing or invalid dividend yield (股息率) with fallbacks
            # Try to find dividend yield using different possible keys
            dividend_yield = None
            
            # Check in order of preference
            if '股息率' in indicators:
                dividend_yield = indicators['股息率']
            elif 'dv_ratio' in indicators:
                dividend_yield = indicators['dv_ratio']
                print(f"Note: Using dv_ratio as fallback for dividend yield for {stock_code}")
            elif '股息率(TTM)' in indicators:
                dividend_yield = indicators['股息率(TTM)']
                print(f"Note: Using 股息率(TTM) as fallback for dividend yield for {stock_code}")
            elif 'dividend_yield' in indicators:
                dividend_yield = indicators['dividend_yield']
                print(f"Note: Using dividend_yield as fallback for dividend yield for {stock_code}")
            elif 'dv_ttm' in indicators:
                dividend_yield = indicators['dv_ttm']
                print(f"Note: Using dv_ttm as fallback for dividend yield for {stock_code}")
            
            # Validate the dividend yield value
            if dividend_yield is None or dividend_yield == 'N/A' or (isinstance(dividend_yield, pd.Series) and (dividend_yield.isna().any() or (dividend_yield == 'N/A').any())):
                print(f"Note: Dividend yield data not available for {stock_code}, setting to 0.0")
                dividend_yield = 0.0
            
            # Store the dividend yield in the indicators
            indicators['股息率'] = dividend_yield
            
            # Save to cache
            indicators_cache[stock_code] = indicators
        else:
            print(f"Warning: No indicator data returned for {stock_code}")
            # Create an empty entry with default values to prevent retries
            indicators_cache[stock_code] = indicators_cache.get(stock_code, {'股息率': 0.0})
    except AttributeError as e:
        if "get_daily_data" in str(e):
            print(f"Warning: Failed to calculate dividend yield using historical price data for {stock_code}. Using default value.")
            indicators_cache[stock_code] = indicators_cache.get(stock_code, {'股息率': 0.0})
        else:
            print(f"Warning: Could not fetch stock indicators for {stock_code}: {e}")
            indicators_cache[stock_code] = indicators_cache.get(stock_code, {'股息率': 0.0})
    except Exception as e:
        print(f"Warning: Could not fetch stock indicators for {stock_code}: {e}")
        # Ensure there's at least an empty entry in the cache
        indicators_cache[stock_code] = indicators_cache.get(stock_code, {'股息率': 0.0})

def fetch_stock_info_parallel(stock_codes, fetcher, stock_info_cache, force_refresh=False):
    """
    Fetch stock information for multiple stock codes in parallel using 20 threads.
    
    Args:
        stock_codes (list): List of stock codes to fetch info for
        fetcher (StockFetcher): StockFetcher instance
        stock_info_cache (dict): Cache for stock info
        force_refresh (bool): Whether to force refresh from source
    """
    print(f"Fetching stock information for {len(stock_codes)} stocks in parallel...")
    
    # Use ThreadPoolExecutor with 20 workers
    with concurrent.futures.ThreadPoolExecutor(max_workers=20) as executor:
        # Create futures for each stock code
        futures = [
            executor.submit(fetch_stock_info, code, fetcher, stock_info_cache, force_refresh)
            for code in stock_codes
        ]
        
        # Process futures as they complete
        for i, future in enumerate(concurrent.futures.as_completed(futures)):
            try:
                future.result()  # Get the result to handle any exceptions
                if (i+1) % 10 == 0:  # Report progress every 10 stocks
                    print(f"Processed {i+1}/{len(stock_codes)} stock info requests")
            except Exception as e:
                print(f"Error fetching stock info in parallel: {e}")
    
    print(f"Finished fetching stock information for {len(stock_codes)} stocks")

def fetch_stock_data_parallel(stock_code, fetcher, stock_info_cache, indicators_cache, force_refresh=False):
    """Fetch both stock info and indicators for a single stock in parallel processing."""
    try:
        if stock_code:
            fetch_stock_info(stock_code, fetcher, stock_info_cache, force_refresh=force_refresh)
            fetch_stock_indicators(stock_code, fetcher, indicators_cache, force_refresh=force_refresh)
    except Exception as e:
        print(f"Error processing stock {stock_code}: {e}")

def display_stocks(stock_data, args, fetcher, stock_info_cache, indicators_cache=None):
    """
    Display stock data - works for both single stock and multiple stocks.
    """
    # Initialize indicators_cache if not provided
    if indicators_cache is None:
        indicators_cache = {}
    
    is_single_stock = (args.stock and not re.search(r'[.*+?^${}()|[\]\\]', args.stock))
    
    # Set appropriate title
    if is_single_stock:
        title = f"Stock Price: {args.stock}"
    else:
        title = "Stock Prices (Realtime)"
        if args.top:
            title += f" - Top {min(args.top, len(stock_data))}"
    
    # For multiple stocks, fetch data in parallel
    stock_codes = []
    for row in stock_data:
        # Try different column names for stock code in order of preference
        stock_code = row.get('代码', '')
        if not stock_code:
            stock_code = row.get('stock_code', '')
        if not stock_code:
            stock_code = row.get('code', '')
        
        if stock_code:
            stock_codes.append(stock_code)
    
    if not stock_codes:
        print("Warning: No valid stock codes found in data")
        return
    
    print(f"Fetching data for {len(stock_codes)} stock{'s' if len(stock_codes) > 1 else ''}...")
    
    # Determine optimal number of workers (threads)
    max_workers = min(20, cpu_count() * 2)  # Limit max workers to avoid overwhelming the API
    
    # Use ThreadPoolExecutor for I/O-bound tasks (API calls)
    with concurrent.futures.ThreadPoolExecutor(max_workers=max_workers) as executor:
        # Create a list of futures
        futures = [
            executor.submit(
                fetch_stock_data_parallel,
                stock_code,
                fetcher,
                stock_info_cache,
                indicators_cache,
                args.force           # <-- propagate force flag
            )
            for stock_code in stock_codes
        ]
        
        # Process futures as they complete
        for future in concurrent.futures.as_completed(futures):
            try:
                future.result()  # This gets the result and handles any exceptions
            except Exception as e:
                print(f"Error in parallel processing: {e}")
    
    print(f"Finished fetching data for {len(stock_codes)} stock{'s' if len(stock_codes) > 1 else ''}")
    
    # Create formatter
    formatter = create_stock_formatter(trend_days=0, full_trend=False)
    
    # Create empty cache dictionaries since we're not using historical data
    trends_cache = {}
    historical_data = {}
    
    # Format rows with line numbers
    formatted_rows = []
    for idx, row in enumerate(stock_data):
        formatted_row = formatter.format_row(row, 
                                           trends_cache=trends_cache, 
                                           historical_data=historical_data, 
                                           stock_info_cache=stock_info_cache,
                                           indicators_cache=indicators_cache)
        
        # Add dividend yield to the formatted row
        stock_code = row.get('代码', '')
        dv_ratio = 'N/A'
        if stock_code and stock_code in indicators_cache:
            indicator_data = indicators_cache[stock_code]
            if isinstance(indicator_data, dict) and '股息率' in indicator_data:
                dv_value = indicator_data['股息率']
                if isinstance(dv_value, str) and '%' in dv_value:
                    dv_ratio = dv_value  # Keep as percentage string
                else:
                    try:
                        dv_ratio = f"{float(dv_value):.2f}%"
                    except (ValueError, TypeError):
                        dv_ratio = 'N/A'
        
        if isinstance(formatted_row, dict):
            # Handle dictionary return
            formatted_row['股息率'] = dv_ratio
            formatted_rows.append({'#': idx+1, **formatted_row})
        elif isinstance(formatted_row, list):
            # Handle list return
            formatted_rows.append([idx+1] + formatted_row + [dv_ratio])
        else:
            # Fallback with basic info
            formatted_rows.append([idx+1, row.get('代码', 'N/A'), row.get('名称', 'N/A'), dv_ratio])
    
    # Add line number column and dividend yield to headers
    # Use ASCII-only header labels to guarantee terminal alignment.
    raw_headers = ['#'] + formatter.get_headers() + ['股息率']

    # Mapping of common Chinese header names to ASCII/English equivalents
    cn_to_en = {
        '代码': 'Code', '名称': 'Name', '当前价': 'Price', '开盘价': 'Open', '最高价': 'High', '最低价': 'Low',
        '昨收': 'PrevClose', '涨跌幅': 'Change%', '涨跌额': 'Change', '振幅': 'Amplitude', '涨速': 'RiseSpeed',
        '5分涨幅': '5minChange', '60日涨幅': '60dChange', '年初至今': 'YTD', '成交量(M)': 'Volume(M)',
        '成交额(M)': 'Amount(M)', '量比': 'VolRatio', '换手率': 'Turnover', '市盈率': 'PE', '市净率': 'PB',
        '总市值(B)': 'MktCap(B)', '流通值(B)': 'FreeFloat(B)', '股息率': 'DV', '行业': 'Industry',
        '总股本(B)': 'Shares(B)', '流通股(B)': 'Float(B)', '上市时间': 'ListingDate', '历史最高': 'AllTimeHigh',
        '最高日期': 'HighDate', '历史最低': 'AllTimeLow', '最低日期': 'LowDate'
    }

    ascii_headers = []
    for i, h in enumerate(raw_headers):
        if isinstance(h, str):
            # Prefer mapped English header
            en = cn_to_en.get(h)
            if not en:
                # Fallback: strip non-ascii characters
                en = ''.join(ch for ch in h if ord(ch) < 128)
                en = en.strip() or f"col{i}"
            ascii_headers.append(en)
        else:
            ascii_headers.append(str(h))

    headers = ascii_headers

    # ---------- REPLACED: uniform colour‑code each row ----------
    coloured_rows = []
    for original_row, formatted_row in zip(stock_data, formatted_rows):
        raw_change = str(original_row.get('涨跌幅', '0')).replace('%', '').replace('+', '')
        try:
            change_val = float(raw_change)
        except ValueError:
            change_val = 0.0
        colour = RED if change_val > 0 else GREEN if change_val < 0 else None
        if colour:
            if isinstance(formatted_row, list):
                for i, cell in enumerate(formatted_row):
                    stripped = ANSI_RE.sub('', str(cell))
                    prefix  = colour if i == 0 else ''
                    suffix  = RESET  if i == len(formatted_row) - 1 else ''
                    formatted_row[i] = f"{prefix}{stripped}{suffix}"
            else:  # dict row
                keys = list(formatted_row.keys())
                for i, k in enumerate(keys):
                    stripped = ANSI_RE.sub('', str(formatted_row[k]))
                    prefix  = colour if i == 0 else ''
                    suffix  = RESET  if i == len(keys) - 1 else ''
                    formatted_row[k] = f"{prefix}{stripped}{suffix}"
        coloured_rows.append(formatted_row)
    # ----------------------------------------------------------

    # Use formatter to display all stock data with type checking
    if coloured_rows and isinstance(coloured_rows[0], list):
        display_table(coloured_rows, headers, title, format_type='yaml' if args.yaml else 'table')
    else:
        display_table(coloured_rows, headers, title)

def process_handlers(df, args, output_dir):
    """Process data using all handlers."""
    # Ensure the output directory exists
    os.makedirs(output_dir, exist_ok=True)
    
    # Fix the parameter order - pass args.yaml as third parameter
    handlers = HandlerFactory.create_handlers(args.web, args.csv, args.yaml, output_dir, 'price')
    timestamp = get_timestamp()
    for handler in handlers:
        handler.handle_data(df, timestamp)

def main():
    try:
        # Parse and validate arguments
        args = parse_arguments()
        validate_arguments(args)
        
        # Setup logging based on debug flag
        log_level = logging.DEBUG if args.debug else logging.WARNING
        logging.basicConfig(
            level=log_level,
            format='%(asctime)s - %(levelname)s - %(message)s' if not args.debug else
                   '%(asctime)s - %(name)s - %(levelname)s - %(filename)s:%(lineno)d - %(message)s'
        )
        logger = logging.getLogger(__name__)
        
        if args.debug:
            logger.debug("Debug mode enabled")
            print("Debug mode enabled")
        
        # Setup output directory
        output_dir = setup_output_directory(args)
        
        # Create stock fetcher
        fetcher = StockFetcher(retries=args.retries, delay=args.delay)
        
        # Fetch data based on arguments
        df = fetch_stock_data(args, fetcher)
        
        # Validate the fetched data
        if df is None or df.empty:
            print(f"No data found for stock{': ' + args.stock if args.stock else 's'}")
            return 1
        
        # Process data using all handlers
        process_handlers(df, args, output_dir)
        
        # After processing data with handlers
        if not df.empty and not args.web and not args.csv:
            # Create an empty stock info cache
            stock_info_cache = {}
            indicators_cache = {}
            
            # If industry filter is specified, first fetch all stock info
            if args.industry and not args.stock:
                print(f"Fetching stock information for industry filtering...")
                stock_data = df.to_dict('records')
                
                # Extract all stock codes
                stock_codes = [row.get('代码', '') for row in stock_data if row.get('代码', '')]
                
                # Fetch stock info for all stocks in parallel
                fetch_stock_info_parallel(stock_codes, fetcher, stock_info_cache, force_refresh=args.force)
                
                # Filter based on industry from stock_info_cache
                if args.industry:
                    filtered_indices = []
                    for idx, row in enumerate(stock_data):
                        stock_code = row.get('代码', '')
                        if stock_code in stock_info_cache:
                            stock_info = stock_info_cache[stock_code]
                            industry = stock_info.get('行业', '')
                            if industry and industry.strip().lower() == args.industry.strip().lower():
                                filtered_indices.append(idx)
                    
                    # Create new filtered dataframe
                    if filtered_indices:
                        df = df.iloc[filtered_indices]
                        print(f"Applied filter: industry '{args.industry}' - {len(df)} stocks remaining")
                    else:
                        print(f"Warning: No stocks found with industry '{args.industry}'")
            
            # Create indicators cache if dividend yield filtering is needed
            indicators_cache = {}
            if args.dividend_yield and not args.stock:
                print(f"Fetching stock indicators for dividend yield filtering...")
                stock_data = df.to_dict('records')
                
                # Fetch indicators for all stocks first
                batch_size = 10
                for i in range(0, len(stock_data), batch_size):
                    batch = stock_data[i:i+batch_size]
                    for row in batch:
                        stock_code = row.get('代码', '')
                        if stock_code:
                            try:
                                fetch_stock_indicators(stock_code, fetcher, indicators_cache, force_refresh=args.force)
                            except Exception as e:
                                print(f"Failed to fetch indicators for {stock_code}: {e}")
                                # Ensure there's at least an empty entry in the cache
                                indicators_cache[stock_code] = indicators_cache.get(stock_code, {'股息率': 0.0})
            
            # Then apply all filters
            df = sort_and_limit_data(df, args, indicators_cache)
            
            # Convert DataFrame to list of dictionaries for formatter
            stock_data = df.to_dict('records')
            
            # Use the unified display function for both single and multiple stocks
            display_stocks(stock_data, args, fetcher, stock_info_cache, indicators_cache)
            
    except Exception as e:
        print(f"Error: {str(e)}")
        return 1

if __name__ == "__main__":
    main()
