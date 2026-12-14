#!/usr/bin/env python3
"""Find undervalued stable stocks based on historical high and recent volatility.

This script identifies stocks that:
1. Have a highest price in the last N years about M times the current price
2. Show low volatility (less than 20%) in the recent 1 year
3. Are potentially undervalued but stable

Usage:
  python find_undervalued_stable_stocks.py
  python find_undervalued_stable_stocks.py --high-ratio-min 2.0 --high-ratio-max 3.0 --volatility-max 20
  python find_undervalued_stable_stocks.py --period 252 --top 30 --debug
  python find_undervalued_stable_stocks.py --cache-root ~/.cache/stock --output results.csv
  python find_undervalued_stable_stocks.py --years 3 --high-ratio-years 2

Flags:
  --high-ratio-min        Minimum ratio of historical high to current price (default 2.0)
  --high-ratio-max        Maximum ratio of historical high to current price (default 3.0)
  --volatility-max        Maximum volatility percentage in recent period (default 20.0)
  --period                Days to check for recent volatility (default 252 = ~1 year)
  --top                   Number of top matches to display (default 20)
  --cache-root            Override cache root (default ~/.cache/stock)
  --output                Save results to CSV file
  --debug                 Verbose logging
  --workers               Number of parallel workers (default 0=auto)
  --years                 Last N years to analyze (default 5)
  --high-ratio-years      Ratio threshold for highest in last N years (default 3)
"""

import argparse
import glob
import json
import os
import sys
from concurrent.futures import ThreadPoolExecutor, as_completed
from dataclasses import dataclass
from typing import List, Optional, Tuple

import numpy as np
import pandas as pd
from tabulate import tabulate


@dataclass
class UndervaluedStableStock:
    """Stock that is potentially undervalued but shows stability."""
    code: str
    name: str
    current_price: float
    historical_high: float
    historical_low: float
    high_ratio: float  # historical_high / current_price
    recent_volatility: float  # percentage volatility in recent period
    volatility_period_days: int
    total_days: int
    avg_price_recent: float  # average price in recent period
    y1_high: float  # Year 1 (0-252 days) highest
    y1_low: float   # Year 1 (0-252 days) lowest
    y2_high: float  # Year 2 (252-504 days) highest
    y2_low: float   # Year 2 (252-504 days) lowest
    y3_high: float  # Year 3 (504-756 days) highest
    y3_low: float   # Year 3 (504-756 days) lowest
    y4_high: float  # Year 4 (756-1008 days) highest
    y4_low: float   # Year 4 (756-1008 days) lowest
    y5_high: float  # Year 5 (1008-1260 days) highest
    y5_low: float   # Year 5 (1008-1260 days) lowest


def load_history(code: str, cache_root: str) -> Tuple[Optional[pd.DataFrame], Optional[str]]:
    """Load historical data from cache and return DataFrame with file path.

    Args:
        code: Stock code
        cache_root: Cache root directory

    Returns:
        Tuple of (DataFrame, file_path) or (None, None) if not found
    """
    pattern = os.path.join(cache_root, code, 'historical_*.json')
    files = glob.glob(pattern)
    if not files:
        return None, None

    # Choose latest modified file for freshness
    files.sort(key=os.path.getmtime, reverse=True)
    fp = files[0]

    try:
        with open(fp, 'r') as f:
            raw = json.load(f)
        data_rows = raw.get('data', {}).get('data') or []
        if not data_rows:
            return None, fp

        df = pd.DataFrame(data_rows)

        # Required columns check
        required_cols = ['日期', '收盘', '最高', '最低']
        if not all(col in df.columns for col in required_cols):
            return None, fp

        # Parse date and sort
        df['日期'] = pd.to_datetime(df['日期'], errors='coerce')
        df = df.dropna(subset=['日期']).sort_values('日期')

        # Convert price columns to float
        df['收盘'] = pd.to_numeric(df['收盘'], errors='coerce')
        df['最高'] = pd.to_numeric(df['最高'], errors='coerce')
        df['最低'] = pd.to_numeric(df['最低'], errors='coerce')

        return df, fp
    except Exception as e:
        return None, fp


def calculate_volatility(prices: np.ndarray) -> float:
    """Calculate price volatility as standard deviation / mean * 100.

    Args:
        prices: Array of prices

    Returns:
        Volatility percentage
    """
    if len(prices) == 0:
        return float('inf')

    prices = np.nan_to_num(prices, nan=0.0, posinf=0.0, neginf=0.0)
    prices = prices[prices > 0]  # Filter out zeros

    if len(prices) == 0:
        return float('inf')

    mean_price = np.mean(prices)
    if mean_price == 0:
        return float('inf')

    std_price = np.std(prices)
    volatility = (std_price / mean_price) * 100

    return float(volatility)


def get_yearly_high_low(df: pd.DataFrame, year_num: int) -> Tuple[float, float]:
    """Get highest and lowest prices for a specific year period.

    Args:
        df: Historical data DataFrame
        year_num: Year number (1=most recent 252 days, 2=252-504 days ago, etc.)

    Returns:
        Tuple of (high, low) prices, or (0.0, 0.0) if insufficient data
    """
    days_per_year = 252
    start_day = (year_num - 1) * days_per_year
    end_day = year_num * days_per_year

    if len(df) < start_day + 1:
        return 0.0, 0.0

    # Get the data for this year period (from the end of the dataframe)
    if len(df) >= end_day:
        year_df = df.tail(end_day).head(days_per_year)
    else:
        # Partial year data available
        year_df = df.tail(len(df) - start_day) if len(df) > start_day else df.tail(min(days_per_year, len(df)))

    if len(year_df) == 0:
        return 0.0, 0.0

    high = float(year_df['最高'].max())
    low = float(year_df['最低'].min()) if '最低' in year_df.columns else float(year_df['收盘'].min())

    return high, low


def get_high_low_last_n_years(df: pd.DataFrame, n_years: int) -> Tuple[float, float]:
    """Get highest and lowest prices in the last N years.

    Args:
        df: Historical data DataFrame
        n_years: Number of years to analyze (1-5)

    Returns:
        Tuple of (high, low) prices in last N years, or (0.0, 0.0) if insufficient data
    """
    days_per_year = 252
    days_needed = n_years * days_per_year

    if len(df) < days_needed:
        # Not enough data, use what we have
        if len(df) == 0:
            return 0.0, 0.0
        recent_df = df
    else:
        recent_df = df.tail(days_needed)

    if len(recent_df) == 0:
        return 0.0, 0.0

    high = float(recent_df['最高'].max())
    low = float(recent_df['最低'].min()) if '最低' in recent_df.columns else float(recent_df['收盘'].min())

    return high, low


def load_stock_names(cache_root: str) -> dict:
    """Load stock names from the realtime cache file.

    Args:
        cache_root: Cache root directory

    Returns:
        Dictionary mapping stock codes to names (without prefix)
    """
    # Look for realtime_*.json files
    names_pattern = os.path.join(cache_root, 'realtime_*.json')
    files = glob.glob(names_pattern)
    if not files:
        print(f"[DEBUG] No realtime cache files found")
        return {}

    # Use the first file found (any realtime file should work)
    fp = files[0]
    print(f"[DEBUG] Loading stock names from: {fp}")

    try:
        with open(fp, 'r') as f:
            data = json.load(f)

        # Extract stock data array
        stock_list = data.get('data', {}).get('data', [])
        if not stock_list:
            print(f"[DEBUG] No stock data found in realtime cache")
            return {}

        # Build mapping: code -> name
        # The realtime data has "代码" (code) and "名称" (name)
        name_map = {}
        for stock in stock_list:
            code = stock.get('代码', '')
            name = stock.get('名称', '')
            if code and name:
                # Remove any prefix (sh/sz/bj) to get raw code
                raw_code = code
                if code.startswith(('sh', 'sz', 'bj')):
                    raw_code = code[2:]
                name_map[raw_code] = name

        print(f"[DEBUG] Loaded {len(name_map)} stock names from realtime cache")
        return name_map
    except Exception as e:
        print(f"[DEBUG] Error loading realtime cache: {e}")
        return {}


def get_prefixed_symbol(symbol: str) -> str:
    """Convert a raw stock code to prefixed format (SH/SZ/BJ) based on code patterns.

    Args:
        symbol: Raw stock code (e.g., '600000')

    Returns:
        Prefixed stock code (e.g., 'sh600000')
    """
    # Shanghai Stock Exchange
    if (symbol.startswith(('600', '601', '603', '605')) or  # Main board
        symbol.startswith('688') or                         # Sci-tech innovation board
        symbol.startswith('900') or                         # B shares
        symbol.startswith('5')):                            # Fund/Rights issue
        return f"sh{symbol}"

    # Shenzhen Stock Exchange
    elif (symbol.startswith(('000', '001', '002')) or       # Main board
         symbol.startswith(('300', '301')) or               # Innovation (ChiNext)
         symbol.startswith('200') or                        # B shares
         symbol.startswith('1') and len(symbol) == 6):      # Fund/Bond
        return f"sz{symbol}"

    # Beijing Stock Exchange
    elif symbol.startswith(('83', '87', '88', '889', '82')):
        return f"bj{symbol}"

    # Special cases
    elif symbol.startswith(('730', '732', '700', '080', '580', '031')):
        if symbol.startswith(('730', '732', '700', '580')) and len(symbol) == 6:
            return f"sh{symbol}"
        else:
            return f"sz{symbol}"

    # If no pattern matched, return as-is
    return symbol


def analyze_stock(code: str, cache_root: str, high_ratio_min: float, high_ratio_max: float,
                 volatility_max: float, period: int, name_map: dict, debug: bool = False,
                 years: int = 5, high_ratio_years: float = 3.0) -> Optional[UndervaluedStableStock]:
    """Analyze a single stock for undervalued + stable criteria.

    Args:
        code: Stock code
        cache_root: Cache root directory
        high_ratio_min: Minimum ratio of historical high to current price
        high_ratio_max: Maximum ratio of historical high to current price
        volatility_max: Maximum allowed volatility percentage
        period: Number of recent days to check for volatility
        name_map: Pre-loaded dictionary mapping stock codes to names
        debug: Enable debug output
        years: Number of years to analyze (default 5)
        high_ratio_years: Ratio threshold for highest in last N years (default 3.0)

    Returns:
        UndervaluedStableStock if criteria met, None otherwise
    """
    df, fp = load_history(code, cache_root)

    if df is None or len(df) == 0:
        if debug:
            print(f"[DEBUG] Skipped {code}: no data")
        return None

    # Get current price (latest closing price)
    current_price = df['收盘'].iloc[-1]
    if pd.isna(current_price) or current_price <= 0:
        if debug:
            print(f"[DEBUG] Skipped {code}: invalid current price")
        return None

    # Get historical high
    historical_high = df['最高'].max()
    if pd.isna(historical_high) or historical_high <= 0:
        if debug:
            print(f"[DEBUG] Skipped {code}: invalid historical high")
        return None

    # Get historical low
    historical_low = df['最低'].min()
    if pd.isna(historical_low) or historical_low <= 0:
        if debug:
            print(f"[DEBUG] Skipped {code}: invalid historical low")
        return None

    # Calculate high ratio (using historical high as before for main criteria)
    high_ratio = historical_high / current_price

    # Check high ratio criteria
    if high_ratio < high_ratio_min or high_ratio > high_ratio_max:
        if debug:
            print(f"[DEBUG] Skipped {code}: high_ratio={high_ratio:.2f} not in range [{high_ratio_min}, {high_ratio_max}]")
        return None

    # Check high ratio for last N years
    high_last_n_years, _ = get_high_low_last_n_years(df, years)
    if high_last_n_years <= 0:
        if debug:
            print(f"[DEBUG] Skipped {code}: no data for last {years} years")
        return None

    high_ratio_n_years = high_last_n_years / current_price
    if high_ratio_n_years < high_ratio_years:
        if debug:
            print(f"[DEBUG] Skipped {code}: high_ratio_last_{years}y={high_ratio_n_years:.2f} < {high_ratio_years}")
        return None

    # Get recent period data for volatility calculation
    recent_df = df.tail(period)
    recent_prices = recent_df['收盘'].to_numpy()

    if len(recent_prices) < min(30, period):  # Need at least 30 days or less if period is smaller
        if debug:
            print(f"[DEBUG] Skipped {code}: insufficient recent data ({len(recent_prices)} days)")
        return None

    # Calculate recent volatility
    recent_volatility = calculate_volatility(recent_prices)

    # Check volatility criteria
    if recent_volatility > volatility_max:
        if debug:
            print(f"[DEBUG] Skipped {code}: volatility={recent_volatility:.2f}% > max {volatility_max}%")
        return None

    # Calculate average recent price
    valid_recent_prices = recent_prices[recent_prices > 0]
    avg_price_recent = float(np.mean(valid_recent_prices)) if len(valid_recent_prices) > 0 else 0.0

    # Calculate yearly highs and lows for the last 5 years
    y1_high, y1_low = get_yearly_high_low(df, 1)
    y2_high, y2_low = get_yearly_high_low(df, 2)
    y3_high, y3_low = get_yearly_high_low(df, 3)
    y4_high, y4_low = get_yearly_high_low(df, 4)
    y5_high, y5_low = get_yearly_high_low(df, 5)

    # Get stock name from pre-loaded map
    name = name_map.get(code, "Unknown")

    result = UndervaluedStableStock(
        code=code,
        name=name,
        current_price=float(current_price),
        historical_high=float(historical_high),
        historical_low=float(historical_low),
        high_ratio=float(high_ratio),
        recent_volatility=float(recent_volatility),
        volatility_period_days=len(recent_prices),
        total_days=len(df),
        avg_price_recent=avg_price_recent,
        y1_high=y1_high,
        y1_low=y1_low,
        y2_high=y2_high,
        y2_low=y2_low,
        y3_high=y3_high,
        y3_low=y3_low,
        y4_high=y4_high,
        y4_low=y4_low,
        y5_high=y5_high,
        y5_low=y5_low
    )

    if debug:
        print(f"[DEBUG] Match found: {code} ({name}) - high_ratio={high_ratio:.2f}, volatility={recent_volatility:.2f}%")

    return result


def process_stock_wrapper(args_tuple):
    """Wrapper for parallel processing."""
    code, cache_root, high_ratio_min, high_ratio_max, volatility_max, period, name_map, debug, years, high_ratio_years = args_tuple
    return analyze_stock(code, cache_root, high_ratio_min, high_ratio_max, volatility_max, period, name_map, debug, years, high_ratio_years)


def find_undervalued_stable_stocks(cache_root: str, high_ratio_min: float = 2.0, high_ratio_max: float = 3.0,
                                   volatility_max: float = 20.0, period: int = 252, top_n: int = 20,
                                   workers: int = 0, debug: bool = False, below_5y_low_only: bool = False,
                                   near_min_low_pct: float = 0.0,
                                   near_all_year_lows_pct: float = 0.0,
                                   near_any_year_low_pct: float = 0.0,
                                   historical_low_only: bool = False,
                                   years: int = 5, high_ratio_years: float = 3.0) -> Tuple[List[UndervaluedStableStock], int]:
    """Find all stocks matching the undervalued + stable criteria.

    Args:
        cache_root: Cache root directory
        high_ratio_min: Minimum ratio of historical high to current price
        high_ratio_max: Maximum ratio of historical high to current price
        volatility_max: Maximum allowed volatility percentage
        period: Number of recent days to check for volatility
        top_n: Number of top results to return
        workers: Number of parallel workers (0=auto)
        debug: Enable debug output
        below_5y_low_only: Only return stocks strictly below all 5-year lows
        years: Number of years to analyze (default 5)
        high_ratio_years: Ratio threshold for highest in last N years (default 3.0)

    Returns:
        Tuple of (top_n results, total_matches_found)
    """
    # Collect all stock codes

    # Scenario flags precedence: if any near_* pct > 0 they override below_5y_low_only filtering
    scenario_min_low = near_min_low_pct > 0.0
    scenario_all_year = near_all_year_lows_pct > 0.0
    scenario_any_year = near_any_year_low_pct > 0.0
    if sum([scenario_min_low, scenario_all_year, scenario_any_year]) > 1:
        if debug:
            print("[DEBUG] Multiple near-year-low scenarios specified; applying intersection logic.")
    # Intersection means stock must satisfy all active scenarios.
    dirs = [d for d in glob.glob(os.path.join(cache_root, '*')) if os.path.isdir(d)]
    codes = [os.path.basename(d) for d in dirs]

    if debug:
        print(f"[DEBUG] Scanning {len(codes)} stock codes...")

    # Load stock names once before parallel processing
    name_map = load_stock_names(cache_root)

    results: List[UndervaluedStableStock] = []

    # Determine number of workers
    if workers <= 0:
        import multiprocessing
        cpu = multiprocessing.cpu_count() or 4
        workers = min(32, cpu + 4)

    if debug:
        print(f"[DEBUG] Using {workers} parallel workers")

    # Parallel processing
    with ThreadPoolExecutor(max_workers=workers) as executor:
        args_list = [(code, cache_root, high_ratio_min, high_ratio_max, volatility_max, period, name_map, debug, years, high_ratio_years)
                     for code in codes]
        futures = [executor.submit(process_stock_wrapper, args) for args in args_list]

        completed = 0
        for future in as_completed(futures):
            result = future.result()
            completed += 1

            if result is not None:
                results.append(result)

            # Progress indicator
            if not debug and completed % 500 == 0:
                print(f"Progress: {completed}/{len(codes)} stocks scanned, {len(results)} matches found")

    if debug:
        print(f"[DEBUG] Finished scanning. Total matches: {len(results)}")

    # Scenario handling
    if scenario_min_low or scenario_all_year or scenario_any_year:
        original_count = len(results)
        filtered_results = []
        for stock in results:
            lows = [stock.y1_low, stock.y2_low, stock.y3_low, stock.y4_low, stock.y5_low]
            valid_lows = [low for low in lows if low > 0]
            if not valid_lows:
                continue
            min_low = min(valid_lows)

            passes_min_low = True
            passes_all_year = True
            passes_any_year = True

            if scenario_min_low:
                lower_bound = stock.current_price * (1 - near_min_low_pct / 100)
                upper_bound = stock.current_price * (1 + near_min_low_pct / 100)
                passes_min_low = lower_bound <= min_low <= upper_bound

            if scenario_all_year:
                passes_all_year = all(low * (1 - near_all_year_lows_pct / 100) <= stock.current_price <= low * (1 + near_all_year_lows_pct / 100)
                                      for low in valid_lows)

            if scenario_any_year:
                passes_any_year = any(low * (1 - near_any_year_low_pct / 100) <= stock.current_price <= low * (1 + near_any_year_low_pct / 100)
                                      for low in valid_lows)

            if passes_min_low and passes_all_year and passes_any_year:
                filtered_results.append(stock)
        results = filtered_results
        if debug:
            print(f"[DEBUG] Filtered to {len(results)} stocks after applying near-year-low scenarios (from {original_count})")
    elif below_5y_low_only or historical_low_only:
        original_count = len(results)
        filtered_results = []
        for stock in results:
            five_year_lows = [stock.y1_low, stock.y2_low, stock.y3_low, stock.y4_low, stock.y5_low]
            valid_lows = [low for low in five_year_lows if low > 0]
            if valid_lows:
                min_low = min(valid_lows)
                # If historical_low_only is True, filter by stock.historical_low
                if historical_low_only:
                    if stock.current_price <= stock.historical_low:
                        filtered_results.append(stock)
                else:
                    if stock.current_price <= min_low:
                        filtered_results.append(stock)
        results = filtered_results
        if debug:
            if historical_low_only:
                print(f"[DEBUG] Filtered to {len(results)} stocks at or below historical low (from {original_count})")
            else:
                print(f"[DEBUG] Filtered to {len(results)} stocks strictly below 5-year lows (from {original_count})")

    # Sort by high_ratio descending (most undervalued first), then by volatility ascending (most stable first)
    results.sort(key=lambda x: (-x.high_ratio, x.recent_volatility))

    total_matches = len(results)
    return results[:top_n], total_matches


def format_output(results: List[UndervaluedStableStock], total_matches: int, high_ratio_min: float,
                 high_ratio_max: float, volatility_max: float, period: int,
                 near_min_low_pct: float = 0.0, near_all_year_lows_pct: float = 0.0, near_any_year_low_pct: float = 0.0,
                 historical_low_only: bool = False):
    """Format and display results in a table.

    Args:
        results: List of matching stocks (top N)
        total_matches: Total number of matches found before limiting to top N
        high_ratio_min: Minimum high ratio used in search
        high_ratio_max: Maximum high ratio used in search
        volatility_max: Maximum volatility used in search
        period: Period used for volatility calculation
    """
    if not results:
        print("\nNo stocks found matching the criteria.")
        return

    data = []
    for i, stock in enumerate(results, 1):
        # Check if current price is lower than all 5-year lows
        five_year_lows = [stock.y1_low, stock.y2_low, stock.y3_low, stock.y4_low, stock.y5_low]
        valid_lows = [low for low in five_year_lows if low > 0]

        is_below_all_lows = False
        is_in_range = False

        if valid_lows:
            min_low = min(valid_lows)

            # Original below-all-lows logic
            if stock.current_price < min_low:
                is_below_all_lows = True

            # Historical low indicator (new requirement)
            is_historical_low = stock.current_price <= stock.historical_low

            # New scenario indicators
            scenario_A = False  # near_min_low
            scenario_B = False  # near_all_year_lows
            scenario_C = False  # near_any_year_low

            if near_min_low_pct > 0:
                a_lower = stock.current_price * (1 - near_min_low_pct / 100)
                a_upper = stock.current_price * (1 + near_min_low_pct / 100)
                scenario_A = a_lower <= min_low <= a_upper

            if near_all_year_lows_pct > 0:
                scenario_B = all(low * (1 - near_all_year_lows_pct / 100) <= stock.current_price <= low * (1 + near_all_year_lows_pct / 100)
                                  for low in valid_lows)

            if near_any_year_low_pct > 0:
                scenario_C = any(low * (1 - near_any_year_low_pct / 100) <= stock.current_price <= low * (1 + near_any_year_low_pct / 100)
                                 for low in valid_lows)

            # Build flag text combining scenarios
            flags = []
            if is_below_all_lows:
                flags.append('⭐BELOW 5Y LOW')
            if is_historical_low:
                flags.append('HIST LOW')
            if scenario_A:
                flags.append(f"A±{near_min_low_pct:.0f}% MINLOW≈CURR")
            if scenario_B:
                flags.append(f"B±{near_all_year_lows_pct:.0f}% CURR≈ALL")
            if scenario_C:
                flags.append(f"C±{near_any_year_low_pct:.0f}% CURR≈ANY")
            flag_text = ','.join(flags)

        # Add indicators (prefix based on priority)
        current_display = f"{stock.current_price:.2f}"
        prefix = ""
        if is_below_all_lows:
            prefix = "⭐"
        elif 'HIST LOW' in flag_text:
            prefix = 'H'
        elif 'A±' in flag_text:
            prefix = 'A'
        elif 'B±' in flag_text:
            prefix = 'B'
        elif 'C±' in flag_text:
            prefix = 'C'
        if prefix:
            current_display = f"{prefix}{stock.current_price:.2f}"

        data.append({
            "Rank": i,
            "Code": stock.code,
            "Name": stock.name,
            "Current": current_display,
            "Hist High": f"{stock.historical_high:.2f}",
            "Hist Low": f"{stock.historical_low:.2f}",
            "Ratio": f"{stock.high_ratio:.2f}x",
            "Vol%": f"{stock.recent_volatility:.1f}",
            "Y1H": f"{stock.y1_high:.2f}" if stock.y1_high > 0 else "-",
            "Y1L": f"{stock.y1_low:.2f}" if stock.y1_low > 0 else "-",
            "Y2H": f"{stock.y2_high:.2f}" if stock.y2_high > 0 else "-",
            "Y2L": f"{stock.y2_low:.2f}" if stock.y2_low > 0 else "-",
            "Y3H": f"{stock.y3_high:.2f}" if stock.y3_high > 0 else "-",
            "Y3L": f"{stock.y3_low:.2f}" if stock.y3_low > 0 else "-",
            "Y4H": f"{stock.y4_high:.2f}" if stock.y4_high > 0 else "-",
            "Y4L": f"{stock.y4_low:.2f}" if stock.y4_low > 0 else "-",
            "Y5H": f"{stock.y5_high:.2f}" if stock.y5_high > 0 else "-",
            "Y5L": f"{stock.y5_low:.2f}" if stock.y5_low > 0 else "-",
            "Flag": flag_text,
        })

    df = pd.DataFrame(data)

    # Create bilingual headers
    headers = list(df.columns)
    chinese_headers = ["排名", "代码", "名称", "当前", "史高", "史低", "倍率", "波动",
                      "1年高", "1年低", "2年高", "2年低", "3年高", "3年低",
                      "4年高", "4年低", "5年高", "5年低", "标记"]
    combined_headers = [f"{eng}\n({chi})" for eng, chi in zip(headers, chinese_headers)]

    print(f"\n{'='*150}")
    print(f"Undervalued Stable Stocks - 5 Year Price History (低估稳定股票 - 5年价格历史)")
    print(f"{'='*150}")
    print(f"Criteria (条件):")
    print(f"  - Historical high ratio: {high_ratio_min}x - {high_ratio_max}x (历史高位比率)")
    print(f"  - Max volatility: {volatility_max}% over ~{period} days (最大波动率)")
    print(f"  - Total matches found: {total_matches} (总共找到)")
    print(f"  - Showing top: {len(results)} (显示前N名)")
    print(f"  - Year periods: Y1=0-252d, Y2=252-504d, Y3=504-756d, Y4=756-1008d, Y5=1008-1260d")
    print(f"  - ⭐ = Current price BELOW all 5-year lows (历史新低)")
    if near_min_low_pct > 0:
        print(f"  - A = 5Y MIN low within ±{near_min_low_pct:.0f}% of current (MINLOW≈CURR)")
    if near_all_year_lows_pct > 0:
        print(f"  - B = Current within ±{near_all_year_lows_pct:.0f}% of EVERY yearly low (CURR≈ALL)")
    if near_any_year_low_pct > 0:
        print(f"  - C = Current within ±{near_any_year_low_pct:.0f}% of ANY yearly low (CURR≈ANY)")
    print(f"{'='*150}\n")

    print(tabulate(df, headers=combined_headers, tablefmt="grid", showindex=False))
    print()


def save_to_csv(results: List[UndervaluedStableStock], output_path: str):
    """Save results to CSV file.

    Args:
        results: List of matching stocks
        output_path: Output CSV file path
    """
    if not results:
        print("No results to save.")
        return

    data = []
    for stock in results:
        # Check if current price is lower than all 5-year lows
        five_year_lows = [stock.y1_low, stock.y2_low, stock.y3_low, stock.y4_low, stock.y5_low]
        valid_lows = [low for low in five_year_lows if low > 0]
        is_below_all_lows = valid_lows and stock.current_price < min(valid_lows)

        # Determine historical-low flag for CSV
        five_year_lows = [stock.y1_low, stock.y2_low, stock.y3_low, stock.y4_low, stock.y5_low]
        valid_lows = [low for low in five_year_lows if low > 0]
        is_below_all_lows = valid_lows and stock.current_price < min(valid_lows)
        is_historical_low = stock.current_price <= stock.historical_low

        data.append({
            "代码": stock.code,
            "名称": stock.name,
            "当前价": stock.current_price,
            "历史最高": stock.historical_high,
            "历史最低": stock.historical_low,
            "高位比": stock.high_ratio,
            "波动率(%)": stock.recent_volatility,
            "近期均价": stock.avg_price_recent,
            "1年最高": stock.y1_high if stock.y1_high > 0 else "",
            "1年最低": stock.y1_low if stock.y1_low > 0 else "",
            "2年最高": stock.y2_high if stock.y2_high > 0 else "",
            "2年最低": stock.y2_low if stock.y2_low > 0 else "",
            "3年最高": stock.y3_high if stock.y3_high > 0 else "",
            "3年最低": stock.y3_low if stock.y3_low > 0 else "",
            "4年最高": stock.y4_high if stock.y4_high > 0 else "",
            "4年最低": stock.y4_low if stock.y4_low > 0 else "",
            "5年最高": stock.y5_high if stock.y5_high > 0 else "",
            "5年最低": stock.y5_low if stock.y5_low > 0 else "",
            "低于5年最低": "是" if is_below_all_lows else "否",
            "是否历史最低": "是" if is_historical_low else "否",
            "波动期天数": stock.volatility_period_days,
            "总天数": stock.total_days,
        })

    df = pd.DataFrame(data)
    df.to_csv(output_path, index=False, encoding='utf-8-sig')
    print(f"\nResults saved to: {output_path}")


def parse_args():
    """Parse command line arguments."""
    p = argparse.ArgumentParser(
        description='Find undervalued stable stocks based on historical high and recent volatility',
        formatter_class=argparse.RawDescriptionHelpFormatter,
        epilog="""
Examples:
  %(prog)s
  %(prog)s --high-ratio-min 2.0 --high-ratio-max 3.0 --volatility-max 20
  %(prog)s --period 252 --top 30 --debug
  %(prog)s --cache-root ~/.cache/stock --output results.csv
  %(prog)s --workers 8 --top 50
  %(prog)s --years 3 --high-ratio-years 2.5
        """
    )

    p.add_argument('--high-ratio-min', type=float, default=2.0,
                   help='Minimum ratio of historical high to current price (default: 2.0)')
    p.add_argument('--high-ratio-max', type=float, default=3.0,
                   help='Maximum ratio of historical high to current price (default: 3.0)')
    p.add_argument('--volatility-max', type=float, default=20.0,
                   help='Maximum volatility percentage in recent period (default: 20.0)')
    p.add_argument('--period', type=int, default=252,
                   help='Days to check for recent volatility (default: 252 = ~1 year)')
    p.add_argument('--top', type=int, default=20,
                   help='Number of top matches to display (default: 20)')
    p.add_argument('--cache-root', default=os.path.expanduser('~/.cache/stock'),
                   help='Cache root path (default: ~/.cache/stock)')
    p.add_argument('--output', type=str,
                   help='Save results to CSV file')
    p.add_argument('--debug', action='store_true',
                   help='Verbose logging')
    p.add_argument('--workers', type=int, default=0,
                   help='Number of parallel workers (default: 0=auto)')
    p.add_argument('--years', type=int, default=5,
                   help='Last N years to analyze (default: 5)')
    p.add_argument('--high-ratio-years', type=float, default=3.0,
                   help='Ratio threshold for highest price in last N years (default: 3.0)')
    p.add_argument('--below-5y-low', action='store_true',
                   help='Only show stocks with current price below ALL 5-year lows (历史新低)')
    # Scenario A: min 5Y low near current price
    p.add_argument('--near-min-low-pct', type=float, default=0.0,
                   help='Keep if absolute 5Y MIN low within ±pct%% of current price (MINLOW≈CURR)')
    # Scenario B: current near ALL yearly lows
    p.add_argument('--near-all-year-lows-pct', type=float, default=0.0,
                   help='Keep if current within ±pct%% of EVERY yearly low (CURR≈ALL)')
    # Scenario C: current near ANY yearly low
    p.add_argument('--near-any-year-low-pct', type=float, default=0.0,
                   help='Keep if current within ±pct%% of AT LEAST ONE yearly low (CURR≈ANY)')

    p.add_argument('--historical-low', action='store_true',
                   help='Only show stocks where current price is at or below historical lowest (历史最低)')

    args = p.parse_args()
    
    # Track which arguments were explicitly set on CLI
    args.explicit_args = set()
    for arg in sys.argv[1:]:
        if arg.startswith('--'):
            args.explicit_args.add(arg.lstrip('--').replace('-', '_'))
    
    return args


def main():
    """Main entry point."""
    args = parse_args()

    # Build criteria message based on explicitly set parameters
    criteria_parts = []
    
    if args.below_5y_low:
        criteria_parts.append("Strictly below 5-year lows")
    elif args.historical_low:
        criteria_parts.append("At or below historical low")
    else:
        # Only show ratio/volatility if they were explicitly set
        ratio_part = []
        if 'high_ratio_min' in args.explicit_args or 'high_ratio_max' in args.explicit_args:
            ratio_part.append(f"High ratio {args.high_ratio_min}x-{args.high_ratio_max}x")
        if 'volatility_max' in args.explicit_args:
            ratio_part.append(f"Volatility <{args.volatility_max}%")
        if ratio_part:
            criteria_parts.append(", ".join(ratio_part))
    
    # Add other explicitly set parameters
    if 'period' in args.explicit_args:
        criteria_parts.append(f"Period {args.period} days")
    if 'years' in args.explicit_args:
        criteria_parts.append(f"Last {args.years} years")
    if 'high_ratio_years' in args.explicit_args:
        criteria_parts.append(f"High ratio >{args.high_ratio_years}x")
    
    filter_desc = ", ".join(criteria_parts) if criteria_parts else "Default criteria"

    print(f"Searching for undervalued stable stocks...")
    print(f"Criteria: {filter_desc}")

    results, total_matches = find_undervalued_stable_stocks(
        cache_root=args.cache_root,
        high_ratio_min=args.high_ratio_min,
        high_ratio_max=args.high_ratio_max,
        volatility_max=args.volatility_max,
        period=args.period,
        top_n=args.top,
        workers=args.workers,
        debug=args.debug,
        below_5y_low_only=args.below_5y_low,
        near_min_low_pct=args.near_min_low_pct,
        near_all_year_lows_pct=args.near_all_year_lows_pct,
        near_any_year_low_pct=args.near_any_year_low_pct,
        historical_low_only=args.historical_low,
        years=args.years,
        high_ratio_years=args.high_ratio_years
    )

    format_output(results, total_matches, args.high_ratio_min, args.high_ratio_max,
                  args.volatility_max, args.period,
                  near_min_low_pct=args.near_min_low_pct,
                  near_all_year_lows_pct=args.near_all_year_lows_pct,
                  near_any_year_low_pct=args.near_any_year_low_pct,
                  historical_low_only=args.historical_low)

    if args.output:
        save_to_csv(results, args.output)

    if args.below_5y_low or args.historical_low:
        desc = 'strictly below 5-year lows' if args.below_5y_low else 'at or below historical low'
        print(f"\nSearch complete. Found {total_matches} stocks {desc}, showing top {len(results)}.")
    else:
        print(f"\nSearch complete. Found {total_matches} total matches, showing top {len(results)}.")


if __name__ == '__main__':
    main()
