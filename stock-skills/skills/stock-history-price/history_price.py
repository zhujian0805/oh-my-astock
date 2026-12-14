#!/usr/bin/env python
import os as _os, sys as _sys
_sys.path.insert(0, _os.path.join(_os.path.dirname(_os.path.abspath(__file__)), "..", "_shared"))

import argparse
import logging
import os
from datetime import datetime
from lib.stock_fetcher import StockFetcher
from lib.stock_handler import HandlerFactory
from lib.stock_processor import StockDataProcessor
import concurrent.futures
from typing import List, Dict, Any, Tuple
import math
import shutil
from lib.display_utils import display_price_trend
from lib.output_formatter import display_table, StockFormatter, create_stock_formatter
import pandas as pd

# Disable SSL verification globally for requests
import requests
from urllib3.exceptions import InsecureRequestWarning
requests.packages.urllib3.disable_warnings(InsecureRequestWarning)

# Monkey patch to disable SSL verification globally
import ssl
ssl._create_default_https_context = ssl._create_unverified_context

# Add color constants
RED = '\033[91m'
GREEN = '\033[92m'
RESET = '\033[0m'

class HistoricalStockFormatter(StockFormatter):
    """Specialized formatter for historical stock data with limited fields"""

    def _configure_fields(self):
        """Configure only the fields available in historical data"""
        # Clear existing fields
        self.field_formatters = []
        
        # Add basic identification fields
        self._add_basic_fields()
        
        # Add date field
        self.add_field(self._create_date_formatter())
        
        # Add price fields in order
        self._add_historical_price_fields()
        
        # Add change fields
        self._add_historical_change_fields()
        
        # Add volume and trading fields
        self._add_historical_trading_fields()
        
        # Add trend field (always included)
        # self._add_trend_fields()
    
    def _create_date_formatter(self):
        """Create date formatter for historical data"""
        from lib.output_formatter import FieldFormatter
        return FieldFormatter("日期", "日期", format_func=lambda value, data, **kwargs: 
                           value.strftime('%Y-%m-%d') if hasattr(value, 'strftime') else str(value))
    
    def _add_historical_price_fields(self):
        """Add only the price fields available in historical data"""
        # Opening price
        self.add_field(self._create_field_formatter("开盘", "开盘"))
        
        # Closing price
        self.add_field(self._create_field_formatter("收盘", "收盘"))
        
        # High price
        self.add_field(self._create_field_formatter("最高", "最高"))
        
        # Low price
        self.add_field(self._create_field_formatter("最低", "最低"))
    
    def _add_historical_change_fields(self):
        """Add only the change fields available in historical data"""
        # Change percentage with coloring
        self.add_field(self._create_change_formatter("涨跌幅", "涨跌幅"))
        
        # Change amount with coloring
        self.add_field(self._create_change_formatter("涨跌额", "涨跌额"))
        
        # Range (振幅)
        self.add_field(self._create_field_formatter("振幅", "振幅", "%"))
    
    def _add_historical_trading_fields(self):
        """Add only the trading fields available in historical data"""
        # Volume in millions
        self.add_field(self._create_field_formatter("成交量(M)", "成交量", scale=0.000001))
        
        # Amount in millions
        self.add_field(self._create_field_formatter("成交额(M)", "成交额", scale=0.000001))
        
        # Turnover rate
        self.add_field(self._create_field_formatter("换手率", "换手率", "%"))
    
    def _create_field_formatter(self, name, key, unit="", scale=1.0):
        """Helper to create a standard field formatter"""
        from lib.output_formatter import FieldFormatter
        return FieldFormatter(name, key, unit=unit, scale=scale)
    
    def _create_change_formatter(self, name, key):
        """Return a plain formatter – row level coloring is now applied globally"""
        from lib.output_formatter import FieldFormatter
        return FieldFormatter(name, key)

    # NEW: apply uniform coloring to the whole row
    def format_row(self, data, **kwargs):
        """Format a row and color the entire line based on 涨跌幅"""
        row = super().format_row(data, **kwargs)

        change = data.get("涨跌幅", 0)
        if change > 0:
            color = RED
        elif change < 0:
            color = GREEN
        else:
            color = ""
        if color:
            row = [f"{color}{cell}{RESET}" for cell in row]
        return row

def create_historical_formatter(trend_days: int = 10, full_trend: bool = False) -> HistoricalStockFormatter:
    """Factory function to create a historical stock formatter"""
    return HistoricalStockFormatter(trend_days=trend_days, full_trend=full_trend)

def parse_args():
    parser = argparse.ArgumentParser(description='Get historical stock data from AKShare')
    parser.add_argument('-s', '--stock', type=str, help='Stock symbol to query (e.g., "600938")')
    parser.add_argument('-w', '--html', action='store_true',
                       help='Save output as HTML table')
    parser.add_argument('-c', '--csv', action='store_true',
                       help='Save output as CSV file')
    parser.add_argument('-r', '--retries', type=int, default=3,
                       help='Number of retries for API calls')
    parser.add_argument('-d', '--delay', type=int, default=2,
                       help='Delay between retries in seconds')
    parser.add_argument('-p', '--path', type=str, default='stock_output',
                       help='Output directory path')
    parser.add_argument('-f', '--force', action='store_true',
                       help='Force refresh of cached data')
    parser.add_argument('--debug', '-D', action='store_true',
                       help='Enable debug logging (verbose output)')
    # add missing short options (all unique)
    parser.add_argument('--start-date', '-b', type=str, default=None,
                       help='Start date in YYYYMMDD format (default: fetch all historical data)')
    parser.add_argument('--end-date', '-e', type=str, default=None,
                       help='End date in YYYYMMDD format (default: today)')
    parser.add_argument('--full-trend', '-t', action='store_true',
                       help='Display complete daily trend instead of weekly aggregation')
    parser.add_argument('--rise', '-u', action='store_true',
                       help='Filter and show only records where 涨跌幅 > 0')
    parser.add_argument('--fall', '-l', action='store_true',
                       help='Filter and show only records where 涨跌幅 < 0')
    parser.add_argument('-y', '--yaml', action='store_true',
                       help='Display output in YAML format')
    group = parser.add_mutually_exclusive_group()
    group.add_argument('--all', '-a', '--all-stock', action='store_true',
                       help='Fetch data for all stocks')
    return parser.parse_args()

def is_today_data_present(df):
    """Check if today's data is present in the dataframe"""
    if df is None or df.empty:
        return False
    
    today = datetime.now().date()
    if '日期' in df.columns:
        latest_date = pd.to_datetime(df['日期']).max().date()
        return latest_date == today
    
    return False

def get_realtime_data_as_record(fetcher, code, stock_name):
    """Fetch real-time data and format it to match historical data format"""
    try:
        # Fetch real-time data
        realtime_df = fetcher.fetch(code, 'realtime')
        if realtime_df is None or realtime_df.empty:
            return None
            
        # Extract the data we need and format it to match historical data structure
        realtime_data = {}
        
        # Map realtime fields to historical fields - adjust these mappings according to your actual data structure
        field_mappings = {
            '最新价': '收盘',    # Latest price as closing price
            '今开': '开盘',      # Opening price today
            '最高': '最高',      # High price
            '最低': '最低',      # Low price
            '涨跌幅': '涨跌幅',  # Change percentage
            '涨跌额': '涨跌额',  # Change amount
            '成交量': '成交量',  # Volume
            '成交额': '成交额',  # Amount
            '换手率': '换手率'   # Turnover rate
        }
        
        # Copy values using the mapping
        record = realtime_df.iloc[0].to_dict() if not realtime_df.empty else {}
        
        for rt_field, hist_field in field_mappings.items():
            if rt_field in record:
                realtime_data[hist_field] = record[rt_field]
        
        # Add today's date
        realtime_data['日期'] = datetime.now()
        
        # Add stock identification
        realtime_data['代码'] = code
        realtime_data['名称'] = stock_name
        
        # Calculate 振幅 if not available directly
        if '振幅' not in realtime_data and '最高' in realtime_data and '最低' in realtime_data and '开盘' in realtime_data:
            realtime_data['振幅'] = ((realtime_data['最高'] - realtime_data['最低']) / realtime_data['开盘']) * 100
        
        print(f"Added today's real-time data for {code}")
        return realtime_data
        
    except Exception as e:
        print(f"Error fetching real-time data for {code}: {e}")
        return None

def process_stock(args: Tuple[str, str, bool, bool, str, str, bool, bool, bool, bool, bool]) -> None:
    code, stock_base_dir, use_csv, use_html, use_yaml, start_date, end_date, full_trend, show_rise, show_fall, force_refresh = args
    try:
        # Create specific output directory for each stock
        output_dir = stock_base_dir
        os.makedirs(output_dir, exist_ok=True)
        
        # Initialize components for this stock
        fetcher = StockFetcher(3, 2)  # Using default retry values for workers
        
        # Get stock info for name and other details
        stock_info = fetcher.get_stock_info(code, force_refresh=force_refresh)
        stock_name = stock_info.get('名称', 'Unknown') if stock_info else 'Unknown'

        # If stock info failed, try to get name from realtime data
        if stock_name == 'Unknown':
            try:
                realtime_df = fetcher.fetch(code, 'realtime')
                if realtime_df is not None and not realtime_df.empty:
                    record = realtime_df.iloc[0].to_dict()
                    stock_name = record.get('名称', record.get('股票简称', 'Unknown'))
                    if stock_name != 'Unknown':
                        print(f"Retrieved stock name from realtime data: {stock_name}")
                        # Update stock_info for cache
                        if stock_info is None:
                            stock_info = {'名称': stock_name}
            except Exception as e:
                print(f"Error fetching realtime data for name: {e}")

        print(f"Processing stock {code} ({stock_name})...")
        
        # Create handlers for this stock
        handlers = [HandlerFactory.create_handler('console', output_dir, 'history')]
        if use_csv:
            handlers.append(HandlerFactory.create_handler('csv', output_dir, 'history'))
        if use_html:
            handlers.append(HandlerFactory.create_handler('web', output_dir, 'history'))
        # Add YAML handler if requested
        if use_yaml:
            handlers.append(HandlerFactory.create_handler('yaml', output_dir, 'history'))
        
        processor = StockDataProcessor(handlers)
        
        # Fetch historical data
        df = fetcher.fetch(code, 'historical', start_date, end_date, force_refresh=force_refresh)
        if df is not None and not df.empty:
            # Add stock code and name columns
            df['代码'] = code
            df['名称'] = stock_name
            
            # Apply rise or fall filters if specified
            if show_rise:
                df = df[df['涨跌幅'] > 0]
                print(f"Filtered rising records for stock {code}")
            if show_fall:
                df = df[df['涨跌幅'] < 0]
                print(f"Filtered falling records for stock {code}")
            
            # Initialize caches for formatter
            trends_cache = {}
            historical_data = {}
            stock_info_cache = {code: stock_info} if stock_info else {}
            
            # Extract trend data if available
            if '涨跌幅' in df.columns:
                trends_cache[code] = df['涨跌幅'].tolist()
            
            # Convert DataFrame to list of dictionaries
            stock_data = df.to_dict('records')
            
            # Check if today's data is included, if not fetch real-time data
            if not is_today_data_present(df):
                realtime_record = get_realtime_data_as_record(fetcher, code, stock_name)
                if realtime_record:
                    # Append (not insert) the real-time data
                    stock_data.append(realtime_record)
                    
                    # Also update the trend data if available
                    if '涨跌幅' in realtime_record and code in trends_cache:
                        trends_cache[code].append(realtime_record['涨跌幅'])
            
            # Create the historical formatter
            formatter = create_historical_formatter(trend_days=30, full_trend=full_trend)
            
            # Display formatted stock data
            display_table(
                [formatter.format_row(row, trends_cache=trends_cache,
                                     stock_info_cache=stock_info_cache) for row in stock_data],
                formatter.get_headers(),
                f"Stock {code} ({stock_name}) Historical Data",
                format_type='yaml' if use_yaml else 'table'
            )
            
            processor.process_data(df, print_data=False)  # Changed to not print data again
            # Determine whether to show full trend or weekly trend
            if full_trend:
                trend = display_price_trend(df, weekly=False)
            else:
                date_range_count = len(df)  # Count the number of elements in the DataFrame
                trend = display_price_trend(df, weekly=(date_range_count > 30))
            print(f"Stock {code} ({stock_name}) trend{trend}")
        else:
            print(f"No data found for stock {code}")
    except Exception as e:
        print(f"Error processing stock {code}: {e}")

def chunk_list(lst: List, chunk_size: int) -> List[List]:
    """Split list into chunks of specified size"""
    return [lst[i:i + chunk_size] for i in range(0, len(lst), chunk_size)]

def main():
    args = parse_args()
    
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
    
    cache_root = '/tmp/stock_api_cache'
    base_dir = (
        os.path.join(cache_root, 'stock_output')
        if args.path == 'stock_output'
        else os.path.join(args.path, 'stock_output')
    )
    
    # Set base output directory
    stock_base_dir = base_dir
    
    if not (args.all or args.stock):
        print("Please provide either --stock or --all option")
        return

    # Initialize components
    fetcher = StockFetcher(args.retries, args.delay)
    
    # Create base output directory with date
    output_dir = os.path.join(stock_base_dir, datetime.now().strftime("%Y-%m-%d"))

    # Set end_date to today if not specified
    end_date = args.end_date if args.end_date else datetime.now().strftime("%Y%m%d")

    if args.all:
        # Fetch all stock codes
        stock_codes = fetcher.get_all_stock_codes(force_refresh=args.force)
        if not stock_codes:
            print("Failed to retrieve stock codes")
            return
            
        print(f"Fetching historical data for {len(stock_codes)} stocks...")
        
        # Create arguments for parallel processing
        process_args = [
            (code, os.path.join(output_dir, code), args.csv, args.html, args.yaml, args.start_date, end_date, args.full_trend, args.rise, args.fall, args.force)
            for code in stock_codes
        ]
        
        # Use ProcessPoolExecutor for parallel processing
        max_workers = 10  # Number of parallel processes
        with concurrent.futures.ProcessPoolExecutor(max_workers=max_workers) as executor:
            # Process stocks in parallel
            list(executor.map(process_stock, process_args))
            
    else:
        # Check if multiple stocks are specified (separated by comma or pipe)
        stock_codes = []
        if args.stock:
            # First check for pipe separator
            if '|' in args.stock:
                stock_codes = [code.strip() for code in args.stock.split('|')]
                print(f"Processing pipe-separated stock codes: {stock_codes}")
            # Then check for comma separator
            elif ',' in args.stock:
                stock_codes = [code.strip() for code in args.stock.split(',')]
                print(f"Processing comma-separated stock codes: {stock_codes}")
            else:
                # Single stock code
                stock_codes = [args.stock]
        
        # Process each stock code
        for stock_code in stock_codes:
            # Create specific output directory for this stock
            stock_output_dir = os.path.join(output_dir, stock_code)
            os.makedirs(stock_output_dir, exist_ok=True)
            
            # Get stock info for name and other details
            stock_info = fetcher.get_stock_info(stock_code, force_refresh=args.force)
            stock_name = stock_info.get('股票简称', 'Unknown') if stock_info else 'Unknown'

            # If stock info failed, try to get name from realtime data
            if stock_name == 'Unknown':
                try:
                    realtime_df = fetcher.fetch(stock_code, 'realtime')
                    if realtime_df is not None and not realtime_df.empty:
                        record = realtime_df.iloc[0].to_dict()
                        stock_name = record.get('名称', record.get('股票简称', 'Unknown'))
                        if stock_name != 'Unknown':
                            print(f"Retrieved stock name from realtime data: {stock_name}")
                            # Update stock_info for cache
                            if stock_info is None:
                                stock_info = {'股票简称': stock_name}
                except Exception as e:
                    print(f"Error fetching realtime data for name: {e}")

            print(f"Processing stock {stock_code} ({stock_name})...")
            
            # Create handlers for this stock
            handlers = [HandlerFactory.create_handler('console', stock_output_dir, 'history')]
            if args.csv:
                handlers.append(HandlerFactory.create_handler('csv', stock_output_dir, 'history'))
            if args.html:
                handlers.append(HandlerFactory.create_handler('web', stock_output_dir, 'history'))
            # Add YAML handler if requested
            if args.yaml:
                handlers.append(HandlerFactory.create_handler('yaml', stock_output_dir, 'history'))
            
            processor = StockDataProcessor(handlers)
            
            try:
                df = fetcher.fetch(stock_code, 'historical', args.start_date, end_date, force_refresh=args.force)
                if df is not None and not df.empty:
                    # Add stock code and name columns
                    df['代码'] = stock_code
                    df['名称'] = stock_name
                    
                    # Apply rise or fall filters if specified
                    if args.rise:
                        df = df[df['涨跌幅'] > 0]
                        print(f"Filtered rising records for stock {stock_code}")
                    if args.fall:
                        df = df[df['涨跌幅'] < 0]
                        print(f"Filtered falling records for stock {stock_code}")
                    
                    # Initialize caches for formatter
                    trends_cache = {}
                    historical_data = {}
                    stock_info_cache = {stock_code: stock_info} if stock_info else {}
                    
                    # Extract trend data if available
                    if '涨跌幅' in df.columns:
                        trends_cache[stock_code] = df['涨跌幅'].tolist()
                    
                    # Convert DataFrame to list of dictionaries
                    stock_data = df.to_dict('records')
                    
                    # Check if today's data is included, if not fetch real-time data
                    if not is_today_data_present(df):
                        realtime_record = get_realtime_data_as_record(fetcher, stock_code, stock_name)
                        if realtime_record:
                            # Append (not insert) the real-time data
                            stock_data.append(realtime_record)
                            
                            # Also update the trend data if available
                            if '涨跌幅' in realtime_record and stock_code in trends_cache:
                                trends_cache[stock_code].append(realtime_record['涨跌幅'])
                    
                    # Create the historical formatter
                    formatter = create_historical_formatter(trend_days=30, full_trend=args.full_trend)
                    
                    # Display formatted stock data
                    display_table(
                        [formatter.format_row(row, trends_cache=trends_cache,
                                            stock_info_cache=stock_info_cache) for row in stock_data],
                        formatter.get_headers(),
                        f"Stock {stock_code} ({stock_name}) Historical Data",
                        format_type='yaml' if args.yaml else 'table'
                    )
                    
                    processor.process_data(df, print_data=False)
                    # Determine whether to show full trend or weekly trend
                    if args.full_trend:
                        trend = display_price_trend(df, weekly=False)
                    else:
                        date_range_count = len(df)
                        trend = display_price_trend(df, weekly=(date_range_count > 30))
                    print(f"\nStock {stock_code} ({stock_name}) trend:{trend}")
                else:
                    print(f"No data found for stock {stock_code}")
            except Exception as e:
                print(f"Error processing stock {stock_code}: {e}")

if __name__ == "__main__":
    main()
