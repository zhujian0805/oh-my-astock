#!/usr/bin/env python
import os as _os, sys as _sys
_sys.path.insert(0, _os.path.join(_os.path.dirname(_os.path.abspath(__file__)), "..", "_shared"))

import pandas as pd
import argparse
import logging
import os
import concurrent.futures
import json  # Replace pickle with json
import time  # For cache timestamp
from datetime import datetime, timedelta
from lib.models import StockData
from lib.formatters import ResultFormatter
from lib.stock_fetcher import StockFetcher
from lib.config import AnalysisConfig, RunConfig
from lib.data_loader import StockDataLoader
from lib.analysis import ConsecutiveMovementStrategy

class ArgParser:
    @staticmethod
    def valid_date(s):
        try:
            return datetime.strptime(s, "%Y%m%d").strftime("%Y%m%d")
        except ValueError:
            msg = "Not a valid date: '{0}'. Use format: YYYYMMDD".format(s)
            raise argparse.ArgumentTypeError(msg)

    @classmethod
    def parse_args(cls) -> RunConfig:
        parser = argparse.ArgumentParser(description='Check stocks for consecutive growth patterns')
        parser.add_argument('-s', '--stock', type=str, required=False,
                          help='Stock code to analyze')
        parser.add_argument('-r', '--rate', type=float, default=8.0,
                          help='Minimum growth rate percentage (default: 8.0)')
        parser.add_argument('-d', '--days', type=int, default=None,
                          help='Number of consecutive days to check (default: check all from 1-7 days)')
        parser.add_argument('--all', '--all-stocks', action='store_true',
                          help='Analyze all stocks')
        parser.add_argument('--start-date', type=cls.valid_date,
                          help='Start date in YYYYMMDD format')
        parser.add_argument('--end-date', type=cls.valid_date,
                          help='End date in YYYYMMDD format')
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
        
        if not args.stock and not args.all:
            parser.error("Either --stock or --all must be specified")
            
        if args.start_date and args.end_date and args.start_date > args.end_date:
            parser.error("Start date must be before end date")
            
        return RunConfig(
            stock_code="all" if args.all else args.stock,
            rate=args.rate,
            days=args.days,
            start_date=args.start_date,
            end_date=args.end_date
        )


class StockAnalyzer:
    """Main controller class"""
    def __init__(self, stock_code: str = None):
        self.stock_code = stock_code
        self.fetcher = StockFetcher()
        self.analysis_strategy = ConsecutiveMovementStrategy()
        self.formatter = ResultFormatter()
        self.data = None  # Cache for stock data
        # Use ~/.cache/stock for cache directory instead of local cache/
        self.cache_dir = os.path.expanduser("~/.cache/stock")
        # Create cache directory if it doesn't exist
        if not os.path.exists(self.cache_dir):
            os.makedirs(self.cache_dir)

    def analyze(self, config: AnalysisConfig):
        self.config = config  # Store config for use in _fetch_from_api
        if self.stock_code == "all":
            self._analyze_all_stocks(config)
        else:
            self._analyze_single_stock(config)

    def _analyze_all_stocks(self, config: AnalysisConfig):
        stock_codes = self.fetcher.get_all_stock_codes()
        print(f"Found {len(stock_codes)} stocks to analyze")
        
        # Process stocks in parallel using ThreadPoolExecutor
        with concurrent.futures.ThreadPoolExecutor(max_workers=15) as executor:
            # Submit all tasks and create a mapping of futures to stock codes
            future_to_stock = {
                executor.submit(self._analyze_stock_parallel, code, config): code 
                for code in stock_codes
            }
            
            # Process results as they complete
            for idx, future in enumerate(concurrent.futures.as_completed(future_to_stock), 1):
                stock_code = future_to_stock[future]
                try:
                    future.result()  # Get the result or exception
                    print(f"Completed analysis for {stock_code} ({idx}/{len(stock_codes)})")
                except Exception as e:
                    print(f"Analysis failed for {stock_code}: {e}")

    def _analyze_stock_parallel(self, stock_code, config):
        """Analyze a single stock in a separate thread"""
        print(f"Analyzing stock {stock_code}")
        analyzer = StockAnalyzer(stock_code)
        analyzer._analyze_single_stock(config)
        return True  # Return success

    def _convert_date(self, date):
        """Convert various date representations to pandas.Timestamp or pd.NaT.

        Uses pandas.to_datetime for flexible parsing (handles strings with
        time component like 'YYYY-MM-DD HH:MM:SS'). Returns pd.NaT when parsing
        fails instead of returning the current time.
        """
        import pandas as pd
        logger = logging.getLogger(__name__)

        # If already a pandas Timestamp or datetime, normalize via to_datetime
        if isinstance(date, (pd.Timestamp, datetime)):
            return pd.to_datetime(date)

        # Let pandas try to parse; coerce invalid -> NaT
        try:
            ts = pd.to_datetime(date, errors='coerce')
            if pd.isna(ts):
                logger.warning("Could not parse date %r; returning NaT", date)
                return pd.NaT
            return ts
        except Exception as e:
            logger.warning("Error parsing date %r: %s", date, e)
            return pd.NaT

    def _create_patched_detail_df(self, original_fn):
        def wrapped(dates_list, rows_list):
            converted_dates = [self._convert_date(date) for date in dates_list]
            return original_fn(converted_dates, rows_list)
        return wrapped

    def _analyze_single_stock(self, config: AnalysisConfig):
        if self.data is None:
            self.data_loader = StockDataLoader(f"./data/{self.stock_code}.csv" if self.stock_code else None)
            self.data = self._fetch_data(config)
            
        if self.data is None or self.data.empty:
            print("No data available for analysis")
            return
            
        results = self.analysis_strategy.analyze(self.data, config)
        
        original_create_detail_df = self.formatter._create_detail_df
        self.formatter._create_detail_df = self._create_patched_detail_df(original_create_detail_df)
        
        try:
            self.formatter.format_results(results, config.min_growth)
        finally:
            self.formatter._create_detail_df = original_create_detail_df

    def _fetch_data(self, config: AnalysisConfig) -> pd.DataFrame:
        # Try cache first
        df = self._get_from_cache(config)
        if df is not None and not df.empty:
            print(f"Using cached data for stock {self.stock_code}")
            return df
            
        # Then try API
        df = self._fetch_from_api(config)
        
        # Store in cache if successful
        if df is not None and not df.empty:
            self._save_to_cache(df, config)
            return df
            
        # Fall back to file if API fails
        print("API fetch failed, trying to read from file...")
        df = self.data_loader.load_data()
        
        # Also cache this data if available
        if df is not None and not df.empty:
            self._save_to_cache(df, config)
            
        return df

    def _get_cache_path(self, config):
        """Generate a unique cache file path based on stock code and date range"""
        start_date = config.start_date or "default"
        end_date = config.end_date or "default"
        # Create subdirectory for each stock code
        stock_cache_dir = os.path.join(self.cache_dir, self.stock_code)
        os.makedirs(stock_cache_dir, exist_ok=True)
        return os.path.join(stock_cache_dir, f"{start_date}_{end_date}.json")

    def _get_from_cache(self, config):
        """Retrieve data from cache if available and not expired"""
        cache_path = self._get_cache_path(config)

        if not os.path.exists(cache_path):
            return None

        # Check if cache is expired (older than 24 hours)
        cache_time = datetime.fromtimestamp(os.path.getmtime(cache_path))
        if datetime.now() - cache_time > timedelta(hours=24):
            print(f"Cache expired for {self.stock_code}")
            return None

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
            print(f"Error loading cache: {e}")
            return None

    def _save_to_cache(self, df, config):
        """Save data to cache as JSON"""
        cache_path = self._get_cache_path(config)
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
            print(f"Saved data to cache for {self.stock_code}")
        except Exception as e:
            print(f"Error saving to cache: {e}")

    def _fetch_from_api(self, config: AnalysisConfig) -> pd.DataFrame:
        try:
            print(f"Fetching data for stock {self.stock_code} from API...")
            end_date = datetime.now().strftime("%Y%m%d")
            start_date = (datetime.now().replace(year=datetime.now().year - 1)).strftime("%Y%m%d")
            
            start_date = config.start_date or start_date
            end_date = config.end_date or end_date
            
            df = self.fetcher.fetch(self.stock_code, "historical", 
                                  start_date=start_date, 
                                  end_date=end_date)
            
            if df is not None and not df.empty:
                df["股票代码"] = self.stock_code
                return df
            return None
        except Exception as e:
            print(f"API fetch failed: {e}")
            return None

def main():
    config = ArgParser.parse_args()
    analyzer = StockAnalyzer(config.stock_code)
    
    if config.days is None:
        for days in range(1, 20):
            print(f"\nAnalyzing for {days} consecutive days:")
            analyzer.analyze(config.create_analysis_config(days))
    else:
        analyzer.analyze(config.create_analysis_config(config.days))

if __name__ == "__main__":
    main()


