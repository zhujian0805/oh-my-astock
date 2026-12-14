import logging
import time
from typing import Optional, List, Dict, Any, Union, Tuple
import pandas as pd
from datetime import datetime, timedelta
import os
import concurrent.futures

# Import our new modules
from .cache.cache_manager import CacheManager
from .fetchers.historical_fetcher import HistoricalFetcher
from .fetchers.realtime_fetcher import RealtimeFetcher
from .fetchers.metadata_fetcher import MetadataFetcher
from .fetchers.dividend_fetcher import DividendFetcher
from .utils.api_utils import retry_on_failure
from .cache.stock_data_cache import StockDataCache  # Import the new cache class

class StockFetcher:
    """
    Main class for fetching stock data, combining functionality from specialized fetchers
    while maintaining backward compatibility with the original implementation.
    """
    def __init__(self, retries: int = 5, delay: int = 5, cache_dir: Optional[str] = None):
        """
        Initialize the stock fetcher with common settings

        Args:
            retries: Maximum number of retry attempts
            delay: Delay between retries in seconds
            cache_dir: Optional custom cache directory (defaults to ~/.cache/stock)
        """
        self.max_retries = retries
        self.retry_delay = delay

        # Use provided cache_dir or default
        if cache_dir is None:
            cache_dir = os.path.expanduser("~/.cache/stock")
        self.cache_dir = cache_dir
        os.makedirs(self.cache_dir, exist_ok=True)

        # Initialize cache manager
        self.cache_manager = CacheManager(self.cache_dir)
        
        # Initialize in-memory data cache
        self.data_cache = StockDataCache()
        
        # Initialize specialized fetchers
        self.historical_fetcher = HistoricalFetcher(self.cache_manager, retries, delay)
        self.realtime_fetcher = RealtimeFetcher(self.cache_manager, retries, delay)
        self.metadata_fetcher = MetadataFetcher(self.cache_manager, retries, delay)
        self.dividend_fetcher = DividendFetcher(self.cache_manager, retries, delay)
        
        # For backward compatibility
        self._stock_names_map = None
        
    def _get_cache_path(self, method: str, params: str, stock_code: Optional[str] = None) -> str:
        """For backward compatibility: delegate to cache manager with optional stock code"""
        return self.cache_manager.get_cache_path(method, params, stock_code=stock_code)
        
    def _save_cache(self, cache_path: str, data: dict):
        """For backward compatibility: delegate to cache manager"""
        self.cache_manager.save_cache(cache_path, data)
        
    def _load_cache(self, cache_path: str, cache_time: int = 86400, force_refresh: bool = False) -> Optional[dict]:
        """For backward compatibility: delegate to cache manager"""
        return self.cache_manager.load_cache(cache_path, cache_time, force_refresh)
    
    def get_cache_status(self) -> Dict[str, int]:
        """Return cache statistics (hits, misses, partial hits)"""
        return self.cache_manager.get_cache_status()
    
    def _process_single_symbol(self, symbol: str, start_date, end_date, i: int, total: int) -> Tuple[str, bool]:
        """
        Process a single symbol for cache warming
        
        Args:
            symbol: Stock symbol to process
            start_date: Start date for historical data
            end_date: End date for historical data
            i: Index of current symbol
            total: Total number of symbols
            
        Returns:
            Tuple of (symbol, success_status)
        """
        try:
            # Check if we already have cache for this symbol
            cache_path = self._get_cache_path('historical', f"{symbol}_{start_date}_{end_date}", stock_code=symbol)
            
            if os.path.exists(cache_path):
                # Check if cache is valid and recent
                cached_data = self._load_cache(cache_path, cache_time=86400*7)  # 7 days cache
                
                if cached_data is not None:
                    # We have valid cache
                    logging.info(f"[{i+1}/{total}] Cache already warm for {symbol}")
                    return symbol, True
            
            # No valid cache, fetch the data
            logging.info(f"[{i+1}/{total}] Warming cache for {symbol}...")
            data = self.get_historical_data(symbol, start_date, end_date, force_refresh=False)
            
            # Verify the data was successfully cached
            if data is not None and not data.empty and len(data) > 0:
                # Double-check that the cache file exists after fetch
                if os.path.exists(cache_path):
                    logging.info(f"✅ Successfully warmed cache for {symbol}")
                    return symbol, True
                else:
                    # Data fetched but cache file doesn't exist - this means caching failed
                    logging.warning(f"⚠️ Data fetched but cache file not created for {symbol}")
                    # Try to save the cache directly
                    try:
                        self._save_cache(cache_path, data.to_dict())
                        if os.path.exists(cache_path):
                            print(f"✅ Successfully saved cache on retry for {symbol}")
                            return symbol, True
                        else:
                            print(f"❌ Failed to create cache file even on direct save for {symbol}")
                            return symbol, False
                    except Exception as cache_e:
                        print(f"❌ Error saving cache for {symbol}: {cache_e}")
                        return symbol, False
            else:
                # No data fetched
                logging.error(f"❌ Failed to fetch data for {symbol}")
                return symbol, False
                
        except Exception as e:
            print(f"Error warming cache for {symbol}: {e}")
            return symbol, False
    
    def warm_cache(self, symbols: List[str], start_date = None, end_date = None, max_workers: int = 10) -> Dict[str, bool]:
        """
        Pre-fetch and cache data for a list of stock symbols in parallel
        
        Args:
            symbols: List of stock symbols to warm cache for
            start_date: Start date for historical data
            end_date: End date for historical data
            max_workers: Maximum number of parallel workers (threads)
            
        Returns:
            Dictionary mapping symbols to success status
        """
        results = {}
        
        # First warm the stock names cache
        self.get_all_stock_names(force_refresh=False)
        
        # Use ThreadPoolExecutor to process symbols in parallel
        with concurrent.futures.ThreadPoolExecutor(max_workers=max_workers) as executor:
            # Submit all tasks
            futures = {
                executor.submit(self._process_single_symbol, symbol, start_date, end_date, i, len(symbols)): symbol
                for i, symbol in enumerate(symbols)
            }
            
            # Process results as they complete
            for future in concurrent.futures.as_completed(futures):
                symbol, success = future.result()
                results[symbol] = success
        
        success_count = sum(results.values())
        logging.info(f"Cache warming complete. Success: {success_count}/{len(symbols)} ({success_count/len(symbols)*100:.2f}%)")
        return results
    
    def check_data_freshness(self, symbol: str, data: pd.DataFrame) -> Tuple[bool, Optional[str], Optional[str]]:
        """Delegate to HistoricalFetcher for backward compatibility"""
        return self.historical_fetcher.check_data_freshness(symbol, data)

    @retry_on_failure(max_retries=5, delay=5)
    def fetch(self, symbol: str, data_type: str = 'realtime', start_date: Optional[str] = None, 
              end_date: Optional[str] = None, force_refresh: bool = False) -> Optional[pd.DataFrame]:
        """
        Generic method to fetch various types of stock data
        
        Args:
            symbol: Stock symbol to fetch data for, or None for all stocks in realtime mode
            data_type: Type of data to fetch ('realtime' or 'historical')
            start_date: Start date for historical data (if applicable)
            end_date: End date for historical data (if applicable)
            force_refresh: Whether to force refresh the cache
            
        Returns:
            DataFrame with requested stock data
        """
        if data_type == 'historical':
            return self.get_historical_data(symbol, start_date, end_date, force_refresh)
        return self.get_realtime_data(symbol, force_refresh)

    @retry_on_failure(max_retries=5, delay=5)
    def get_historical_data(self, symbol: str, start_date: Optional[str], end_date: Optional[str], 
                            force_refresh: bool = False) -> Optional[pd.DataFrame]:
        """Delegate to HistoricalFetcher"""
        return self.historical_fetcher.get_historical_data(symbol, start_date, end_date, force_refresh)

    @retry_on_failure(max_retries=5, delay=5)
    def get_realtime_data(self, symbol: Optional[str] = None, force_refresh: bool = False) -> Optional[pd.DataFrame]:
        """Delegate to RealtimeFetcher"""
        return self.realtime_fetcher.get_realtime_data(symbol, force_refresh)

    def get_all_stock_names(self, force_refresh: bool = False) -> dict:
        """Delegate to MetadataFetcher"""
        self._stock_names_map = self.metadata_fetcher.get_all_stock_names(force_refresh)
        return self._stock_names_map
            
    def get_stock_name(self, symbol: str) -> str:
        """Delegate to MetadataFetcher"""
        return self.metadata_fetcher.get_stock_name(symbol)

    @retry_on_failure(max_retries=5, delay=5)
    def get_stock_info(self, symbol: str, force_refresh: bool = False) -> dict:
        """
        Enhanced method to get stock info with memory caching
        
        Args:
            symbol: Stock symbol to get info for
            force_refresh: Whether to force refresh the cache
            
        Returns:
            Dictionary with stock information
        """
        # First check in-memory cache if not forcing refresh
        if not force_refresh:
            cached_info = self.data_cache.get_stock_info(symbol)
            if cached_info is not None:
                logging.debug(f"Memory cache hit for stock info: {symbol}")
                return cached_info
        
        # Fetch from persistent cache or API
        info = self.metadata_fetcher.get_stock_info(symbol, force_refresh)
        
        # Store in memory cache
        if info:
            self.data_cache.set_stock_info(symbol, info)
        
        return info

    @retry_on_failure(max_retries=5, delay=5)
    def get_stock_indicators(self, symbol: str, force_refresh: bool = False) -> Optional[Dict[str, Any]]:
        """
        Enhanced method to get stock indicators with memory caching
        
        Args:
            symbol: Stock symbol to fetch indicators for
            force_refresh: Whether to force refresh the cache
            
        Returns:
            Dictionary with stock technical indicators data
        """
        # First check in-memory cache if not forcing refresh
        if not force_refresh:
            cached_indicators = self.data_cache.get_stock_indicators(symbol)
            if cached_indicators is not None:
                logging.debug(f"Memory cache hit for stock indicators: {symbol}")
                return cached_indicators
        
        # Fetch from persistent cache or API
        indicators = self.metadata_fetcher.get_stock_indicators(symbol, force_refresh)
        
        # Store in memory cache
        if indicators is not None:
            self.data_cache.set_stock_indicators(symbol, indicators)
        
        return indicators

    def get_all_stock_codes(self, force_refresh: bool = False) -> List[str]:
        """Delegate to MetadataFetcher"""
        return self.metadata_fetcher.get_all_stock_codes(force_refresh)

    @retry_on_failure(max_retries=5, delay=5)
    def get_industry_board_data(self, force_refresh: bool = False) -> Optional[pd.DataFrame]:
        """
        Get industry board data
        
        Args:
            force_refresh: Whether to force refresh the cache
            
        Returns:
            DataFrame with industry board data
        """
        cache_path = self._get_cache_path('industry_board', 'data')
        cached_data = self._load_cache(cache_path, cache_time=3600, force_refresh=force_refresh)
        if cached_data is not None:
            return pd.DataFrame(cached_data)

        try:
            industry_data = ak.stock_board_industry_name_em()
            if industry_data is not None and not industry_data.empty:
                self._save_cache(cache_path, industry_data.to_dict())
                return industry_data
            return None
        except Exception as e:
            print(f"Error fetching industry board data: {e}")
            return None

    @retry_on_failure(max_retries=5, delay=5)
    def get_industry_board_detail(self, force_refresh: bool = False) -> Optional[pd.DataFrame]:
        """
        Get detailed industry board data
        
        Args:
            force_refresh: Whether to force refresh the cache
            
        Returns:
            DataFrame with detailed industry board data
        """
        # Implementation remains the same, no delegation yet
        cache_path = self._get_cache_path('industry_board_detail', 'data')
        cached_data = self._load_cache(cache_path, cache_time=1800, force_refresh=force_refresh)
        if cached_data is not None:
            return pd.DataFrame(cached_data)

        try:
            import akshare as ak
            from datetime import datetime, timedelta
            
            board_df = ak.stock_board_industry_name_em()
            if board_df is None or board_df.empty:
                return None
                
            end_date = datetime.now().strftime("%Y%m%d")
            start_date = (datetime.now() - timedelta(days=7)).strftime("%Y%m%d")
            
            data_list = []
            for index, row in board_df.iterrows():
                try:
                    hist_df = ak.stock_board_industry_hist_em(
                        symbol=row["板块名称"],
                        start_date=start_date,
                        end_date=end_date,
                        adjust=""
                    )
                    
                    if hist_df is not None and not hist_df.empty:
                        latest = hist_df.iloc[-1].to_dict()
                        latest["板块名称"] = row["板块名称"]
                        latest["板块代码"] = row["板块代码"]
                        for col in ["最新价", "涨跌额", "总市值", "上涨家数", "下跌家数", "领涨股票", "领涨股票-涨跌幅"]:
                            if col in row:
                                latest[col] = row[col]
                        data_list.append(latest)
                except Exception as e:
                    print(f"Error fetching data for {row['板块名称']}: {e}")
                    continue
                    
            if not data_list:
                return board_df
                
            result_df = pd.DataFrame(data_list)
            
            numeric_cols = ['开盘', '收盘', '最高', '最低', '成交量', '成交额', '振幅', '涨跌幅', '换手率']
            for col in numeric_cols:
                if col in result_df.columns:
                    result_df[col] = pd.to_numeric(result_df[col], errors='coerce')
            
            if '涨跌幅' in result_df.columns and '换手率' in result_df.columns:
                result_df['量价强度'] = result_df['涨跌幅'] * result_df['换手率']
                
            if '成交额' in result_df.columns:
                result_df['成交额（亿）'] = result_df['成交额'] / 1e8
                
            if '成交量' in result_df.columns:
                result_df['成交量（万手）'] = result_df['成交量'] / 10000
            
            result_df = result_df.dropna(subset=['涨跌幅'], how='any')
            
            self._save_cache(cache_path, result_df.to_dict())
            
            return result_df
            
        except Exception as e:
            print(f"Error fetching detailed industry board data: {e}")
            return None

    def get_financial_report(self, date_str):
        """
        Fetch financial performance report (业绩报表) for a given date.
        
        Args:
            date_str (str): Date in YYYYMMDD format (e.g., 20220331)
            
        Returns:
            pd.DataFrame: DataFrame containing financial report data
        """
        try:
            import akshare as ak
            return ak.stock_yjbb_em(date=date_str)
        except Exception as e:
            print(f"Error fetching financial report: {e}")
            return None
    
    @retry_on_failure(max_retries=5, delay=5)
    def get_stock_indicators(self, symbol: str, force_refresh: bool = False) -> Optional[Dict[str, Any]]:
        """
        Enhanced method to get stock indicators with memory caching
        
        Args:
            symbol: Stock symbol to fetch indicators for
            force_refresh: Whether to force refresh the cache
            
        Returns:
            Dictionary with stock technical indicators data
        """
        # First check in-memory cache if not forcing refresh
        if not force_refresh:
            cached_indicators = self.data_cache.get_stock_indicators(symbol)
            if cached_indicators is not None:
                logging.debug(f"Memory cache hit for stock indicators: {symbol}")
                return cached_indicators
        
        # Fetch from persistent cache or API
        indicators = self.metadata_fetcher.get_stock_indicators(symbol, force_refresh)
        
        # Store in memory cache
        if indicators is not None:
            self.data_cache.set_stock_indicators(symbol, indicators)
        
        return indicators

    def fetch_stock_list(self, force_refresh=False):
        """
        Fetch just the list of stocks with basic information (faster than full data)
        
        Args:
            force_refresh (bool): Whether to force refresh cache
            
        Returns:
            DataFrame: Basic stock information (code and name)
        """
        cache_key = "stock_list"
        
        # Check memory cache first
        if not force_refresh and cache_key in self.memory_cache:
            print("Using in-memory cached stock list")
            return self.memory_cache[cache_key]
            
        # Check disk cache
        cache_path = os.path.join('/tmp/stock_api_cache', 'stock_list.pkl')
        
        if not force_refresh and os.path.exists(cache_path):
            cache_time = datetime.datetime.fromtimestamp(os.path.getmtime(cache_path))
            now = datetime.datetime.now()
            age = now - cache_time
            
            if age.total_seconds() < 24 * 3600:  # 24 hours
                try:
                    df = pd.read_pickle(cache_path)
                    self.memory_cache[cache_key] = df
                    print("Using disk cached stock list")
                    return df
                except Exception as e:
                    print(f"Failed to load stock list cache: {e}")
        
        try:
            # Use a lighter API call to just get stock codes and names
            print("Fetching stock list from API...")
            df = ak.stock_zh_a_spot_em()
            
            if df is not None and not df.empty:
                # Keep only essential columns to save memory
                essential_cols = ['代码', '名称']
                df = df[[col for col in essential_cols if col in df.columns]]
                
                # Cache the results
                self.memory_cache[cache_key] = df
                try:
                    os.makedirs(os.path.dirname(cache_path), exist_ok=True)
                    df.to_pickle(cache_path)
                except Exception as e:
                    print(f"Failed to save stock list cache: {e}")
                    
                return df
            else:
                print("No stock list data returned from API")
                return None
                
        except Exception as e:
            print(f"Error fetching stock list: {e}")
            return None

    # Dividend-related methods
    def get_dividend_detail(self, symbol: str, force_refresh: bool = False) -> Optional[pd.DataFrame]:
        """
        获取指定股票的分红配送详情
        Get dividend distribution details for a specific stock with caching
        
        Args:
            symbol: Stock symbol (e.g., "300073")
            force_refresh: Whether to force refresh the cache
            
        Returns:
            DataFrame with dividend details or None if failed
        """
        return self.dividend_fetcher.get_dividend_detail(symbol, force_refresh)
    
    def get_latest_dividend_detail(self, symbol: str, force_refresh: bool = False) -> Optional[pd.DataFrame]:
        """
        获取指定股票的最新分红配送详情 - 只返回最新记录
        Get latest dividend distribution details for a specific stock - only return latest record
        
        Args:
            symbol: Stock symbol (e.g., "300073")
            force_refresh: Whether to force refresh the cache
            
        Returns:
            DataFrame with latest dividend details or None if failed
        """
        return self.dividend_fetcher.get_latest_dividend_detail(symbol, force_refresh)
    
    def get_dividend_yield(self, symbol: str, force_refresh: bool = False) -> Optional[float]:
        """
        获取指定股票的最新股息率 (现金分红-股息率)
        Get the latest dividend yield (现金分红-股息率) for a specific stock
        
        Args:
            symbol: Stock symbol (e.g., "300073")
            force_refresh: Whether to force refresh the cache
            
        Returns:
            Float value of dividend yield (as decimal, e.g., 0.05 for 5%) or None if not available
        """
        return self.dividend_fetcher.get_dividend_yield(symbol, force_refresh)
    
    def get_stocks_by_dividend_yield(self, symbols: List[str], min_yield: float = 0.0, 
                                   max_yield: float = float('inf'), force_refresh: bool = False) -> Dict[str, float]:
        """
        根据股息率筛选股票
        Filter stocks by dividend yield
        
        Args:
            symbols: List of stock symbols to check
            min_yield: Minimum dividend yield (as decimal, e.g., 0.05 for 5%)
            max_yield: Maximum dividend yield (as decimal, e.g., 0.10 for 10%)
            force_refresh: Whether to force refresh the cache
            
        Returns:
            Dictionary mapping qualifying stock symbols to their dividend yields
        """
        return self.dividend_fetcher.get_stocks_by_dividend_yield(symbols, min_yield, max_yield, force_refresh)
    
    def apply_dividend_yield_filter(self, df: pd.DataFrame, filter_condition: str) -> pd.DataFrame:
        """
        应用股息率过滤条件 (股息率以小数形式存储，如0.05表示5%)
        Apply dividend yield filter condition (dividend yield stored as decimal, e.g., 0.05 means 5%)
        
        Args:
            df: DataFrame with dividend details
            filter_condition: Filter condition string (e.g., '>5', '<3' - will be converted to decimal)
            
        Returns:
            Filtered DataFrame
        """
        return self.dividend_fetcher.apply_dividend_yield_filter(df, filter_condition)
