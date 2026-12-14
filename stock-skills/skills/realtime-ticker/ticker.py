#!/usr/bin/env python
import os as _os, sys as _sys
_sys.path.insert(0, _os.path.join(_os.path.dirname(_os.path.abspath(__file__)), "..", "_shared"))

import time
import argparse
import logging
from datetime import datetime, date
from typing import List, Dict, Any
import signal
import sys
from lib.stock_fetcher import StockFetcher
import shutil
from tabulate import tabulate
import termios
import tty
import select
import numpy as np
import os
import json
import pandas as pd
import asyncio
import aiofiles
from lib.display_utils import format_trend_arrow, format_trend_triangle
import concurrent.futures
import akshare as ak
import logging  # Add this import for the logging module
from lib.output_formatter import (
    DateEncoder, format_value, color_change, color_price, format_changes, 
    format_common_row, format_trend_row, display_table, get_stock_headers,
    GREEN, RED, RESET, BOLD
)

class DisplayStrategy:
    """Default display strategy for formatting stock data."""
    def __init__(self, only_trend: bool = False, full_trend: bool = False):
        self.only_trend = only_trend
        self.full_trend = full_trend

    def format_row(self, stock_data: Dict[str, Any], trends_cache: Dict[str, List[float]], 
                   historical_data: Dict[str, Any], stock_info_cache: Dict[str, Any], 
                   trend_days: int, indicators_cache: Dict[str, Any] = None) -> List:
        """Format row with dividend yield information if available"""
        if self.only_trend:
            row = format_trend_row(stock_data, trends_cache, trend_days, full_trend=self.full_trend)
        else:
            row = format_common_row(stock_data, trends_cache, historical_data, stock_info_cache, trend_days, full_trend=self.full_trend)
        
        # Add dividend yield if available
        if indicators_cache and stock_data.get('代码') in indicators_cache:
            code = stock_data.get('代码')
            indicator_data = indicators_cache.get(code, {})
            dv_ratio = indicator_data.get('股息率', 'N/A')
            
            # Format dividend yield value
            if isinstance(dv_ratio, str) and '%' in dv_ratio:
                dv_ratio = dv_ratio.replace('%', '')
            
            try:
                dv_ratio_float = float(dv_ratio)
                # Don't apply color here, just use plain formatting
                dv_ratio_formatted = f"{dv_ratio_float:.2f}%"
            except (ValueError, TypeError):
                dv_ratio_formatted = "N/A"
                
            row.append(dv_ratio_formatted)
            
        # Apply coloring to the entire row based on 涨跌幅 value
        return self._apply_row_color(row, stock_data)
    
    def _apply_row_color(self, row: List, stock_data: Dict[str, Any]) -> List:
        """Apply color to the entire row based on the 涨跌幅 value"""
        # Check if 涨跌幅 exists in the data
        change_pct = stock_data.get('涨跌幅', 0)
        
        # Skip coloring if no change
        if change_pct == 0:
            return row
            
        # Determine color based on change value
        if change_pct > 0:  # Positive change - RED
            color = RED
        else:  # Negative change - GREEN
            color = GREEN
            
        # Process each cell to apply row coloring while preserving trend column formatting
        colored_row = []
        for i, item in enumerate(row):
            # Convert to string if needed
            item_str = str(item)
            
            # Skip uniform coloring for trend column (which contains special trend characters)
            # These characters include '△' or '▲' or '▼' or '▽' which are used for trend indicators
            if '△' in item_str or '▲' in item_str or '▼' in item_str or '▽' in item_str or '⬆' in item_str or '⬇' in item_str or '↑' in item_str or '↓' in item_str:
                # This is a trend column - preserve original coloring
                colored_row.append(item_str)
                continue
            
            # For non-trend columns, strip any existing color codes
            clean_item = item_str
            if RESET in clean_item:
                # Strip common color codes
                clean_item = clean_item.replace(RED, '').replace(GREEN, '').replace(RESET, '')
            
            # Apply uniform color for non-trend columns
            colored_row.append(f"{color}{clean_item}{RESET}")
            
        return colored_row

class StockMonitor:
    def __init__(self, stock_codes: List[str], interval: int = 5, trend_days: int = 10, 
                 only_trend: bool = False, full_trend: bool = False, force_refresh: bool = False, 
                 rise: bool = False, fall: bool = False, dividend_yield_filters: List[str] = None):
        self.stock_codes = stock_codes
        self.interval = interval
        self.trend_days = min(max(trend_days, 1), 360)
        self.only_trend = only_trend
        self.full_trend = full_trend
        self.force_refresh = force_refresh
        self.rise = rise
        self.fall = fall
        self.dividend_yield_filters = dividend_yield_filters or []
        self.fetcher = StockFetcher()
        self.running = True
        signal.signal(signal.SIGINT, self._handle_signal)
        self.term_width = shutil.get_terminal_size().columns
        self.headers = get_stock_headers(only_trend, trend_days, full_trend)
        # Add dividend yield to headers if not only showing trends
        if not only_trend:
            self.headers.append("股息率(DV)")
        
        # Save terminal settings BEFORE any modifications
        try:
            self.old_settings = termios.tcgetattr(sys.stdin)
            # Don't set cbreak mode here - we'll do it later
        except:
            self.old_settings = None
            
        self.trends_cache = {}
        self.last_trend_update = 0
        self.cache_duration = 1800  # 30 minutes cache duration
        self.history_cache_duration = 86400  # 24 hours cache duration for historical data
        self.cache_dir = '/tmp/stock_history'
        os.makedirs(self.cache_dir, exist_ok=True)
        self.historical_data = {}
        self.stock_info_cache = {}
        self.indicators_cache = {}  # New cache for stock indicators including dividend yield
        self.executor = concurrent.futures.ThreadPoolExecutor(max_workers=min(32, len(stock_codes)))
        self.display_strategy = self._select_display_strategy(only_trend, full_trend)
        
        # Set up terminal for non-blocking input - do this AFTER saving old settings
        self.terminal_setup_successful = False
        try:
            if self.old_settings is not None:
                tty.setcbreak(sys.stdin.fileno())
                # Set stdin to non-blocking mode
                import fcntl
                self.old_flags = fcntl.fcntl(sys.stdin, fcntl.F_GETFL)
                fcntl.fcntl(sys.stdin, fcntl.F_SETFL, self.old_flags | os.O_NONBLOCK)
                self.terminal_setup_successful = True
        except:
            # If terminal setup fails, disable keyboard input checking
            self.old_flags = None

    def _select_display_strategy(self, only_trend: bool, full_trend: bool) -> DisplayStrategy:
        return DisplayStrategy(only_trend=only_trend, full_trend=full_trend)

    def _handle_signal(self, signum, frame):
        print("\nGracefully shutting down...")
        self.running = False
        self._restore_terminal()

    def _restore_terminal(self):
        """Restore terminal settings to their original state."""
        # First restore file descriptor flags
        if hasattr(self, 'old_flags') and self.old_flags is not None:
            try:
                import fcntl
                fcntl.fcntl(sys.stdin, fcntl.F_SETFL, self.old_flags)
            except:
                pass
        
        # Then restore terminal settings
        if hasattr(self, 'old_settings') and self.old_settings is not None:
            try:
                termios.tcsetattr(sys.stdin, termios.TCSADRAIN, self.old_settings)
            except:
                pass

    def _check_keyboard_input(self) -> bool:
        """Check for keyboard input without blocking."""
        # Skip keyboard check if terminal setup failed
        if not self.terminal_setup_successful:
            return False
            
        try:
            # Check if input is available
            if select.select([sys.stdin], [], [], 0)[0]:
                # Read the available input
                key = sys.stdin.read(1)
                # Only return True if we actually read a quit key
                if key and key in ['q', 'Q', '\x1b', '\x03']:  # Added Ctrl+C (\x03)
                    self._handle_signal(None, None)
                    return True
        except (IOError, OSError):
            # Ignore IO errors which can occur when stdin is not ready
            pass
        return False

    async def _save_trends_cache(self, code: str, changes: List[float]):
        cache_path = self._get_cache_path(code)
        try:
            serializable_changes = [float(x) if isinstance(x, np.floating) else x for x in changes]
            async with aiofiles.open(cache_path, 'w') as f:
                await f.write(json.dumps({
                    'timestamp': time.time(),
                    'changes': serializable_changes
                }))
        except Exception as e:
            print(f"Error saving trends cache: {e}")

    async def _save_historical_cache(self, code: str, data: Dict[str, Any]):
        cache_path = self._get_historical_cache_path(code)
        try:
            serializable_data = {
                'high_price': float(data['high_price']),
                'high_date': data['high_date'],  # No manual conversion needed
                'low_price': float(data['low_price']),
                'low_date': data['low_date']  # No manual conversion needed
            }
            
            async with aiofiles.open(cache_path, 'w') as f:
                await f.write(json.dumps({
                    'timestamp': time.time(),
                    'historical': serializable_data
                }, cls=DateEncoder))  # Use custom encoder
        except Exception as e:
            print(f"Error saving historical cache for {code}: {e}")

    async def _load_cached_data(self, filepath: str, duration: int = None, min_data_length: int = None) -> Dict:
        if self.force_refresh:
            return None
            
        try:
            if os.path.exists(filepath):
                async with aiofiles.open(filepath, 'r') as f:
                    content = await f.read()
                    data = json.loads(content)
                    cache_age = time.time() - data['timestamp']
                    
                    # Set default cache duration if not specified
                    if duration is None:
                        duration = self.cache_duration
                        
                    # Check if cache is still valid
                    if cache_age < duration:
                        # Check if the cached data has enough entries
                        if min_data_length is not None:
                            # For trend data
                            if 'changes' in data and len(data.get('changes', [])) < min_data_length:
                                return None  # Force refresh if data is insufficient
                            # For historical data
                            elif 'historical' in data and len(data.get('historical', {})) < min_data_length:
                                return None  # Force refresh if data is insufficient
                                
                        # Log cache hit
                        logging.debug(f"Cache hit for {filepath}, age: {cache_age:.2f}s, max age: {duration}s")
                        return data
                    else:
                        # Log cache expiration
                        logging.debug(f"Cache expired for {filepath}, age: {cache_age:.2f}s, max age: {duration}s")
        except json.JSONDecodeError:
            logging.warning(f"Corrupted cache file: {filepath}, removing")
            try:
                os.remove(filepath)  # Remove corrupted cache file
            except:
                pass
        except Exception as e:
            logging.error(f"Error loading cache from {filepath}: {str(e)}")
            
        return None

    def _get_cache_path(self, code: str) -> str:
        """Get the path for the history cache file"""
        # Ensure the cache directory exists
        os.makedirs(self.cache_dir, exist_ok=True)
        return os.path.join(self.cache_dir, f"{code}_history.json")

    def _get_historical_cache_path(self, code: str) -> str:
        return os.path.join(self.cache_dir, f"{code}_historical.json")

    async def _get_historical_data(self, code: str) -> pd.DataFrame:
        try:
            # Only load from cache if not forcing a refresh
            if not self.force_refresh:
                trends_cache = await self._load_cached_data(self._get_cache_path(code), min_data_length=self.trend_days)
                historical_cache = await self._load_cached_data(
                    self._get_historical_cache_path(code), self.history_cache_duration
                )
                
                if trends_cache and historical_cache:
                    self.trends_cache[code] = trends_cache['changes']
                    self.historical_data[code] = historical_cache['historical']
                    return None
            
            # When forcing refresh or cache is insufficient, make API call
            print(f"Fetching historical data for {code} (force_refresh={self.force_refresh})...")
            hist_data = await asyncio.get_running_loop().run_in_executor(
                None, lambda: self.fetcher.get_historical_data(code, None, None, self.force_refresh)
            )
            if hist_data is not None:
                # Check both '日期' and 'date' columns
                date_col = '日期' if '日期' in hist_data.columns else 'date'
                if date_col in hist_data.columns:
                    hist_data[date_col] = pd.to_datetime(hist_data[date_col])
            return hist_data
        except Exception as e:
            print(f"Error fetching historical data for {code}: {e}")
            return None

    async def _update_trends(self):
        update_tasks = []
        for code in self.stock_codes:
            trends_cache = await self._load_cached_data(self._get_cache_path(code), min_data_length=self.trend_days)
            historical_cache = await self._load_cached_data(
                self._get_historical_cache_path(code), 
                self.history_cache_duration
            )
            
            if trends_cache and historical_cache:
                self.trends_cache[code] = trends_cache['changes']
                self.historical_data[code] = historical_cache['historical']
                continue
            
            hist_data = await self._get_historical_data(code)
            
            if hist_data is not None:
                # Check for column name - use '收盘' if exists, otherwise use 'close'
                close_column = '收盘' if '收盘' in hist_data.columns else 'close'
                
                closes = hist_data[close_column].values
                changes = np.diff(closes) / closes[:-1] * 100
                trend_data = changes[-self.trend_days:].tolist()
                self.trends_cache[code] = trend_data
                update_tasks.append(self._save_trends_cache(code, trend_data))

                if code not in self.historical_data:
                    max_idx = hist_data[close_column].idxmax()
                    min_idx = hist_data[close_column].idxmin()
                    
                    # Ensure we're using the right date column too
                    date_column = '日期' if '日期' in hist_data.columns else 'date'
                    
                    max_date = pd.to_datetime(hist_data.loc[max_idx, date_column]).strftime('%Y-%m-%d')
                    min_date = pd.to_datetime(hist_data.loc[min_idx, date_column]).strftime('%Y-%m-%d')
                    
                    historical = {
                        'high_price': float(hist_data.loc[max_idx, close_column]),
                        'high_date': max_date,
                        'low_price': float(hist_data.loc[min_idx, close_column]),
                        'low_date': min_date
                    }
                    self.historical_data[code] = historical
                    update_tasks.append(self._save_historical_cache(code, historical))
            else:
                self.trends_cache[code] = [0] * self.trend_days
                self.historical_data[code] = {
                    'high_price': 0, 'high_date': 'N/A',
                    'low_price': 0, 'low_date': 'N/A'
                }
        
        if update_tasks:
            await asyncio.gather(*update_tasks)
        self.last_trend_update = time.time()

    async def _update_stock_info(self):
        for code in self.stock_codes:
            if code not in self.stock_info_cache:
                info = await asyncio.get_running_loop().run_in_executor(
                    None, self.fetcher.get_stock_info, code
                )
                self.stock_info_cache[code] = info
            
            # Fetch dividend yield data
            if code not in self.indicators_cache:
                try:
                    indicators = await asyncio.get_running_loop().run_in_executor(
                        None, self.fetcher.get_stock_indicators, code
                    )
                    
                    # Process indicators data
                    if indicators is not None:
                        # Convert DataFrame to dictionary if needed
                        if isinstance(indicators, pd.DataFrame) and 'item' in indicators.columns and 'value' in indicators.columns:
                            indicator_dict = {}
                            for _, row in indicators.iterrows():
                                indicator_dict[row['item']] = row['value']
                            indicators = indicator_dict
                        
                        # Try to find dividend yield using different possible keys
                        dividend_yield = None
                        if '股息率' in indicators:
                            dividend_yield = indicators['股息率']
                        elif 'dv_ratio' in indicators:
                            dividend_yield = indicators['dv_ratio']
                        elif '股息率(TTM)' in indicators:
                            dividend_yield = indicators['股息率(TTM)']
                        elif 'dividend_yield' in indicators:
                            dividend_yield = indicators['dividend_yield']
                        
                        # Validate and set dividend yield
                        if dividend_yield is None or dividend_yield == 'N/A':
                            dividend_yield = 0.0
                            
                        # Ensure the value is stored with consistent key
                        indicators['股息率'] = dividend_yield
                        self.indicators_cache[code] = indicators
                    else:
                        self.indicators_cache[code] = {'股息率': 0.0}
                except Exception as e:
                    print(f"Warning: Could not fetch dividend yield for {code}: {e}")
                    self.indicators_cache[code] = {'股息率': 0.0}

    def _format_row(self, stock_data: Dict[str, Any]) -> List:
        return self.display_strategy.format_row(
            stock_data, self.trends_cache, self.historical_data, 
            self.stock_info_cache, self.trend_days, self.indicators_cache
        )

    async def _fetch_stock_data(self, code: str, df: pd.DataFrame):
        """
        Fetch and format stock data for a specific stock code.
        Supports both formats: with market prefix (sh/sz) and without.
        """
        if df is None or df.empty:
            return None
            
        # Extract the numeric part of the code (remove 'sh' or 'sz' prefix if present)
        numeric_code = code
        if code.startswith(('sh', 'sz')):
            numeric_code = code[2:]
        
        # Try to find the stock in the DataFrame using both formats
        stock_data = df[df['代码'] == code]
        
        # If not found with the original code, try with the numeric part
        if stock_data.empty and code != numeric_code:
            stock_data = df[df['代码'] == numeric_code]
        
        # If still not found and numeric_code was used, try with sh/sz prefix
        if stock_data.empty and code == numeric_code:
            # Try with sh prefix
            stock_data = df[df['代码'] == f'sh{code}']
            
            # If still not found, try with sz prefix
            if stock_data.empty:
                stock_data = df[df['代码'] == f'sz{code}']
        
        if stock_data.empty:
            return None
            
        return self._format_row(stock_data.iloc[0])

    def _filter_stock_data(self, df: pd.DataFrame) -> pd.DataFrame:
        """Filter stock data based on rise or fall flags."""
        if self.rise:
            return df[df['涨跌幅'] > 0]  # Keep rows where 涨跌幅 > 0
        elif self.fall:
            return df[df['涨跌幅'] < 0]  # Keep rows where 涨跌幅 < 0
        return df

    def _parse_dividend_yield_filter(self, filter_str: str) -> tuple:
        """Parse dividend yield filter string like '>5' or '<2' into operator and value."""
        filter_str = filter_str.strip()
        if filter_str.startswith('>='):
            return '>=', float(filter_str[2:])
        elif filter_str.startswith('<='):
            return '<=', float(filter_str[2:])
        elif filter_str.startswith('>'):
            return '>', float(filter_str[1:])
        elif filter_str.startswith('<'):
            return '<', float(filter_str[1:])
        elif filter_str.startswith('='):
            return '=', float(filter_str[1:])
        else:
            # If no operator, assume equals
            return '=', float(filter_str)

    def _apply_dividend_yield_filter(self, stock_code: str) -> bool:
        """Check if stock passes dividend yield filters."""
        if not self.dividend_yield_filters:
            return True
            
        # Get dividend yield for this stock
        if stock_code not in self.indicators_cache:
            return False  # Skip stocks without dividend yield data
            
        dividend_yield = self.indicators_cache[stock_code].get('股息率', 0.0)
        
        # Convert to float if it's a string
        if isinstance(dividend_yield, str):
            try:
                dividend_yield = float(dividend_yield.replace('%', ''))
            except (ValueError, TypeError):
                return False
                
        # Apply all filters (AND condition)
        for filter_str in self.dividend_yield_filters:
            try:
                operator, value = self._parse_dividend_yield_filter(filter_str)
                
                if operator == '>' and not (dividend_yield > value):
                    return False
                elif operator == '>=' and not (dividend_yield >= value):
                    return False
                elif operator == '<' and not (dividend_yield < value):
                    return False
                elif operator == '<=' and not (dividend_yield <= value):
                    return False
                elif operator == '=' and not (dividend_yield == value):
                    return False
                    
            except (ValueError, TypeError) as e:
                print(f"Warning: Invalid dividend yield filter '{filter_str}': {e}")
                return False
                
        return True

    async def monitor_stocks(self):
        try:
            await self._update_stock_info()
            await self._update_trends()

            # Apply dividend yield filter after loading stock info
            if self.dividend_yield_filters:
                filtered_codes = [code for code in self.stock_codes if self._apply_dividend_yield_filter(code)]
                if not filtered_codes:
                    print(f"No stocks match the dividend yield criteria: {', '.join(self.dividend_yield_filters)}")
                    return
                self.stock_codes = filtered_codes
                print(f"Monitoring {len(self.stock_codes)} stocks matching dividend yield criteria")

            last_update = 0
            while self.running:
                current_time = time.time()

                if current_time - last_update >= self.interval:
                    try:
                        await self._update_trends()

                        # Fetch data
                        df = await asyncio.get_running_loop().run_in_executor(
                            self.executor, self.fetcher.fetch, None, 'realtime'
                        )

                        if df is not None and not df.empty:
                            # Filter data based on rise or fall flags
                            df = self._filter_stock_data(df)

                            # Process filtered data
                            fetch_tasks = [self._fetch_stock_data(code, df) for code in self.stock_codes]
                            rows = await asyncio.gather(*fetch_tasks)
                            rows = [row for row in rows if row is not None]

                            print("\033[H\033[J", end="")  # Clear screen
                            title = f"Stock Monitor - {datetime.now().strftime('%Y-%m-%d %H:%M:%S')}"
                            display_table(rows, self.headers, title)
                            print(f"\nUpdate interval: {self.interval} seconds")
                            print("Press 'q' or 'Esc' to quit")

                        last_update = current_time

                    except Exception as e:
                        print(f"\nError: {e}")

                if self._check_keyboard_input():
                    return
                await asyncio.sleep(1)
        finally:
            self.executor.shutdown(wait=True)
            # Always restore terminal settings
            self._restore_terminal()

def display_sse_summary(format_type='table'):
    """Display Shanghai Stock Exchange market summary."""
    try:
        stock_sse_summary_df = ak.stock_sse_summary()
        title = "SSE Market Summary"
        display_table(stock_sse_summary_df.values.tolist(), stock_sse_summary_df.columns.tolist(), title, format_type=format_type)
        return True
    except Exception as e:
        print(f"Error fetching SSE summary: {e}")
        return False

def display_industry_board(format_type='table'):
    """Display industry board data with detailed information."""
    try:
        # Try to get the detailed industry data
        fetcher = StockFetcher()
        industry_data = fetcher.get_industry_board_detail()
        
        # If detailed data failed, try to get basic data
        if industry_data is None:
            industry_data = fetcher.get_industry_board_data()
            
        if industry_data is not None and not industry_data.empty:
            # Sort by transaction amount or volume in descending order
            if '成交额（亿）' in industry_data.columns:
                industry_data = industry_data.sort_values(by='成交额（亿）', ascending=False)
            elif '成交量（万手）' in industry_data.columns:
                industry_data = industry_data.sort_values(by='成交量（万手）', ascending=False)
            elif '成交额' in industry_data.columns:
                industry_data = industry_data.sort_values(by='成交额', ascending=False)
            elif '成交量' in industry_data.columns:
                industry_data = industry_data.sort_values(by='成交量', ascending=False)
            elif '涨跌幅' in industry_data.columns:
                industry_data = industry_data.sort_values(by='涨跌幅', ascending=False)
            
            # Format display columns
            display_columns = []
            title = "Industry Board Data - Sorted by Trading Volume/Amount"
            
            # Select important columns to display based on what's available
            priority_columns = [
                '板块名称', '最新价', '涨跌幅', '涨跌额', '成交额（亿）', '成交量（万手）', 
                '换手率', '量价强度', '上涨家数', '下跌家数', '领涨股票', '领涨股票-涨跌幅'
            ]
            
            # Use only columns that exist in the dataframe
            display_columns = [col for col in priority_columns if col in industry_data.columns]
            
            # If we have fewer than 3 display columns, use all columns
            if len(display_columns) < 3:
                display_columns = industry_data.columns.tolist()
            
            # Display the data as a table
            display_table(
                industry_data[display_columns].values.tolist(), 
                display_columns, 
                title,
                format_type=format_type
            )
            
            return True
        print("No industry board data available.")
        return False
    except Exception as e:
        print(f"Error displaying industry board data: {e}")
        return False

def display_financial_report(date_str=None, format_type='table'):
    """Display financial performance reports (业绩报表) for a given date.
    
    Financial report fields:
    - 序号 (int64): ID/sequence number
    - 股票代码 (object): Stock code
    - 股票简称 (object): Stock name
    - 每股收益 (float64): Earnings per share (unit: yuan)
    - 营业总收入-营业总收入 (float64): Total operating revenue (unit: yuan)
    - 营业总收入-同比增长 (float64): Year-over-year growth in total operating revenue (unit: %)
    - 营业总收入-季度环比增长 (float64): Quarter-over-quarter growth in total operating revenue (unit: %)
    - 净利润-净利润 (float64): Net profit (unit: yuan)
    - 净利润-同比增长 (float64): Year-over-year growth in net profit (unit: %)
    - 净利润-季度环比增长 (float64): Quarter-over-quarter growth in net profit (unit: %)
    - 每股净资产 (float64): Net assets per share (unit: yuan)
    - 净资产收益率 (float64): Return on equity (unit: %)
    - 每股经营现金流量 (float64): Operating cash flow per share (unit: yuan)
    - 销售毛利率 (float64): Gross profit margin (unit: %)
    - 所处行业 (object): Industry
    - 最新公告日期 (object): Latest announcement date
    """
    try:
        if date_str is None or date_str == '':
            # If no date provided, use the latest quarter end date
            today = date.today()
            if today.month <= 3:
                # Q4 of previous year
                date_str = f"{today.year-1}1231"
            elif today.month <= 6:
                # Q1 of current year
                date_str = f"{today.year}0331"
            elif today.month <= 9:
                # Q2 of current year
                date_str = f"{today.year}0630"
            else:
                # Q3 of current year
                date_str = f"{today.year}0930"
        
        # Use the StockFetcher to get financial report data
        fetcher = StockFetcher()
        financial_data = fetcher.get_financial_report(date_str)
        
        if financial_data is not None and not financial_data.empty:
            # Format the date for display
            display_date = f"{date_str[:4]}-{date_str[4:6]}-{date_str[6:]}"
            title = f"Financial Performance Report (业绩报表) - {display_date}"
            
            # Select key columns for display if all are present
            priority_columns = [
                '股票代码', '股票简称', '每股收益', '净利润-净利润', '净利润-同比增长', 
                '营业总收入-营业总收入', '营业总收入-同比增长', '净资产收益率', 
                '销售毛利率', '所处行业', '最新公告日期'
            ]
            
            # Use only columns that exist in the dataframe
            display_columns = [col for col in priority_columns if col in financial_data.columns]
            
            # If we have fewer than expected columns, use all columns
            if len(display_columns) < 5 and not financial_data.empty:
                display_columns = financial_data.columns.tolist()
            
            # Sort by a relevant column (e.g., EPS or ROE)
            if "每股收益" in financial_data.columns:
                financial_data = financial_data.sort_values(by="每股收益", ascending=False)
            elif "基本每股收益" in financial_data.columns:
                financial_data = financial_data.sort_values(by="基本每股收益", ascending=False)
            elif "净资产收益率" in financial_data.columns:
                financial_data = financial_data.sort_values(by="净资产收益率", ascending=False)
            
            # Display the data as a table
            display_table(
                financial_data[display_columns].values.tolist(), 
                display_columns, 
                title,
                format_type=format_type
            )
            
            print("\nNote: 营业总收入, 净利润 (单位: 元); 增长率 (单位: %)")
            
            return True
        
        print(f"No financial report data available for date: {date_str}")
        return False
    except Exception as e:
        print(f"Error displaying financial report data: {e}")
        return False

def display_market_statistics(df: pd.DataFrame = None, top_n: int = 20, format_type='table') -> bool:
    """Display market-wide statistics including limit up/down counts and significant movers.
    
    Args:
        df: DataFrame containing market data. If None, fetches fresh data.
        top_n: Number of top gainers and losers to display (default: 20)
        
    Returns:
        bool: True if statistics were successfully displayed, False otherwise.
    """
    try:
        if df is None or df.empty:
            # Fetch fresh data if none provided
            fetcher = StockFetcher()
            df = fetcher.fetch(None, 'realtime')
            
        if df is None or df.empty:
            print("Error: Could not fetch market data for statistics.")
            return False
            
        # Calculate statistics
        limitup = len(df.loc[(df['涨跌幅'] >= 9.5)])
        limitdown = len(df.loc[(df['涨跌幅'] <= -9.5)])

        up5 = len(df.loc[(df['涨跌幅'] >= 5)])
        down5 = len(df.loc[(df['涨跌幅'] <= -5)])
        
        up_count = len(df.loc[(df['涨跌幅'] > 0)])
        down_count = len(df.loc[(df['涨跌幅'] < 0)])
        flat_count = len(df.loc[(df['涨跌幅'] == 0)])
        
        total_stocks = len(df)
        
        # Create a rich display with colors - RED for rises, GREEN for falls (Chinese market convention)
        print(f"\n{BOLD}市场统计 - Market Statistics{RESET}")
        print("=" * 50)
        print(f"涨停数(Limit Up): {RED}{limitup}{RESET}   跌停数(Limit Down): {GREEN}{limitdown}{RESET}")
        print(f"涨幅大于5%数(>5% Gain): {RED}{up5}{RESET}  跌幅大于5%数(>5% Loss): {GREEN}{down5}{RESET}")
        print("-" * 50)
        print(f"上涨家数(Up): {RED}{up_count}{RESET} ({RED}{up_count/total_stocks*100:.1f}%{RESET})")
        print(f"下跌家数(Down): {GREEN}{down_count}{RESET} ({GREEN}{down_count/total_stocks*100:.1f}%{RESET})")
        print(f"平盘家数(Flat): {flat_count} ({flat_count/total_stocks*100:.1f}%)")
        print(f"总计(Total): {total_stocks}")
        print("=" * 50)
        print(f"数据时间(Data Time): {datetime.now().strftime('%Y-%m-%d %H:%M:%S')}")
        
        # Show top gainers and losers side by side - now using top_n parameter
        top_gainers = df.sort_values(by='涨跌幅', ascending=False).head(top_n)
        top_losers = df.sort_values(by='涨跌幅', ascending=True).head(top_n)
        
        # Determine display width
        terminal_width = shutil.get_terminal_size().columns
        col_width = min(40, terminal_width // 2 - 2)  # Ensure columns fit within terminal
        
        print("\n" + "=" * terminal_width)
        header_format = f"{{:^{col_width}}}|{{:^{col_width}}}"
        print(header_format.format(f"📈 Top {top_n} Gainers", f"📉 Top {top_n} Losers"))
        print("-" * terminal_width)
        
        # Create the rows to print side by side
        row_format = f"{{:{col_width}}}|{{:{col_width}}}"
        for i in range(max(len(top_gainers), len(top_losers))):
            gainer_str = ""
            loser_str = ""
            
            if i < len(top_gainers):
                row = top_gainers.iloc[i]
                gainer_str = f"{row['代码']} {row['名称']}: {RED}+{row['涨跌幅']:.2f}%{RESET}"
                
            if i < len(top_losers):
                row = top_losers.iloc[i]
                loser_str = f"{row['代码']} {row['名称']}: {GREEN}{row['涨跌幅']:.2f}%{RESET}"
                
            print(row_format.format(gainer_str, loser_str))
        
        print("=" * terminal_width)
        
        return True
        
    except Exception as e:
        print(f"Error displaying market statistics: {e}")
        return False

def main():
    monitor = None  # Initialize monitor to None
    
    def signal_handler(sig, frame):
        if monitor:
            monitor._handle_signal(None, None)
        else:
            # If monitor wasn't created yet, just restore terminal manually
            try:
                old_settings = termios.tcgetattr(sys.stdin)
                termios.tcsetattr(sys.stdin, termios.TCSADRAIN, old_settings)
            except:
                pass
        print("\nReceived CTRL+C, exiting...")
        sys.exit(0)

    parser = argparse.ArgumentParser(description='Real-time stock price monitor')
    parser.add_argument('stocks', nargs='?', default='',
                      help='Stock codes to monitor (e.g., 600938,600570 or 600938 600570). If not provided, shows top stocks by volume.')
    parser.add_argument('-i', '--interval', type=int, default=60,
                      help='Update interval in seconds (default: 60)')
    parser.add_argument('-d', '--days', type=int, default=10,
                      help='Number of days to show in trend (1-360, default: 10)')
    parser.add_argument('-t', '--top', type=int, default=10,
                      help='Number of top stocks by volume to show when no stocks specified (default: 10)')
    parser.add_argument('-o', '--only-trend', action='store_true',
                      help='Only display stock code, name and trend')
    parser.add_argument('-F', '--full-trend', action='store_true',
                      help='Display full trend information including amplitude')
    parser.add_argument('-R', '--force', action='store_true',
                      help='Force refresh cache')
    parser.add_argument('-s', '--sse-summary', action='store_true',
                      help='Show SSE market summary')
    parser.add_argument('-I', '--industry', action='store_true',
                      help='Show industry board data')
    parser.add_argument('-y', '--financial-report', '--yjbb', nargs='?', const='', metavar='DATE',
                      help='Show financial performance report (业绩报表). Optional date in format YYYYMMDD (e.g., 20220331)')
    parser.add_argument('-S', '--stats', action='store_true',
                      help='Show market-wide statistics')
    parser.add_argument('-r', '--rise', action='store_true', 
                        help='Show only stocks with 涨跌幅 > 0')
    parser.add_argument('-f', '--fall', action='store_true', 
                        help='Show only stocks with 涨跌幅 < 0')
    parser.add_argument('-Y', '--yaml', action='store_true',
                      help='Display output in YAML format')
    parser.add_argument('-v', '--dividend-yield', type=str, action='append',
                      help='Filter by dividend yield (e.g., ">5", "<2"). Can specify multiple times for AND condition.')
    parser.add_argument('--debug', '-D', action='store_true',
                      help='Enable debug logging (verbose output)')
    args = parser.parse_args()
    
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

    if args.sse_summary:
        if display_sse_summary(format_type='yaml' if args.yaml else 'table') and not args.stocks:
            sys.exit(0)
            
    if args.industry:
        if display_industry_board(format_type='yaml' if args.yaml else 'table') and not args.stocks:
            sys.exit(0)
            
    if args.financial_report is not None:
        if display_financial_report(args.financial_report, format_type='yaml' if args.yaml else 'table') and not args.stocks:
            sys.exit(0)
            
    if args.stats:
        if display_market_statistics(top_n=args.top, format_type='yaml' if args.yaml else 'table') and not args.stocks:
            sys.exit(0)

    stock_codes = []
    if args.stocks:
        for item in args.stocks.split():
            stock_codes.extend(item.split(','))
        stock_codes = [code.strip() for code in stock_codes if code.strip()]
    else:
        try:
            df = StockFetcher().fetch(None, 'realtime')
            if df is not None and not df.empty:
                if args.rise:
                    df = df[df['涨跌幅'] > 0]  # Filter for stocks with 涨跌幅 > 0
                elif args.fall:
                    df = df[df['涨跌幅'] < 0]  # Filter for stocks with 涨跌幅 < 0
                df = df.sort_values(by='成交量', ascending=False)
                
                # Get more stocks initially if dividend yield filter is applied
                # because we'll filter them out later
                top_n = args.top * 10 if args.dividend_yield else args.top
                stock_codes = df['代码'].head(top_n).tolist()
            if not stock_codes:
                print("Error: Could not fetch top stocks. Please provide stock codes manually.")
                sys.exit(1)
        except Exception as e:
            print(f"Error fetching top stocks: {e}")
            sys.exit(1)

    monitor = StockMonitor(stock_codes, args.interval, args.days, 
                          args.only_trend, args.full_trend, args.force, 
                          args.rise, args.fall, args.dividend_yield)
    
    signal.signal(signal.SIGINT, signal_handler)
    
    try:
        loop = asyncio.new_event_loop()
        asyncio.set_event_loop(loop)
        loop.run_until_complete(monitor.monitor_stocks())
    except Exception as e:
        if monitor:
            monitor._restore_terminal()
        print(f"\nError: {e}")
        print("Exiting...")
    finally:
        if monitor:
            monitor._restore_terminal()
        loop.close()

if __name__ == "__main__":
    main()
