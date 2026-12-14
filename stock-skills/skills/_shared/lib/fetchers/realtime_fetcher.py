import akshare as ak
import pandas as pd
import logging
import time
import inspect
import os
from typing import Optional, List, Dict, Any, Tuple
from .base_fetcher import BaseFetcher
from ..utils.api_utils import retry_on_failure

# Custom logger function to include file and line information
def log_with_location(level, message):
    # Get the caller's frame information
    caller_frame = inspect.currentframe().f_back
    filename = os.path.basename(caller_frame.f_code.co_filename)
    lineno = caller_frame.f_lineno
    
    # Get the configured logger instead of using root logger
    logger = logging.getLogger('stock_evaluator')
    
    # Log with location information
    logging_methods = {
        'debug': logger.debug,
        'info': logger.info,
        'warning': logger.warning,
        'error': logger.error,
        'critical': logger.critical
    }
    
    log_msg = f"[{filename}:{lineno}] {message}"
    logging_methods[level](log_msg)

class RealtimeFetcher(BaseFetcher):
    """Specialized fetcher for realtime stock data with built-in caching and fallback mechanisms."""
    
    def __init__(self, *args, **kwargs):
        super().__init__(*args, **kwargs)
        self._all_stocks_data = None  # Cache for all stocks data
        self._last_fetch_time = 0  # Timestamp of last fetch
        self._cache_ttl = 120  # Time to live for cache in seconds (2 minutes)
        
        # Define all data sources once in the constructor
        self._all_stocks_sources = [
            {"name": "stock_zh_a_spot_em", "func": lambda: ak.stock_zh_a_spot_em()},
            {"name": "stock_zh_a_spot", "func": lambda: ak.stock_zh_a_spot()}
        ]
    
    def _normalize_stock_data(self, stock_data: pd.DataFrame) -> pd.DataFrame:
        """
        Normalize stock data to a standard format with consistent column names
        
        Args:
            stock_data: DataFrame with stock data
            
        Returns:
            Normalized DataFrame with standardized column names
        """
        if stock_data is None or stock_data.empty:
            return stock_data
            
        # Standard column names
        expected_columns = [
            '代码', '名称', '最新价', '涨跌额', '涨跌幅', 
            '成交量', '成交额', '开盘', '最高', '最低',
            '今开', '昨收', '换手率', '市盈率', '时间戳'
        ]
        
        # Mapping from possible column names to standard column names
        common_mappings = {
            # Standard mappings
            'code': '代码',
            'name': '名称',
            'price': '最新价',
            'current': '最新价',
            'current_price': '最新价',
            'change': '涨跌额',
            'price_change': '涨跌额',
            'pct_change': '涨跌幅',
            'percent_change': '涨跌幅',
            'volume': '成交量',
            'vol': '成交量',
            'amount': '成交额',
            'turnover': '成交额',
            'open': '开盘',
            'high': '最高',
            'low': '最低',
            'open_price': '今开',
            'yesterday_close': '昨收',
            'prev_close': '昨收',
            'turnover_rate': '换手率',
            'pe_ratio': '市盈率',
            'pe': '市盈率',
            'timestamp': '时间戳',
            
            # adata API specific mappings
            'stock_code': '代码',
            'short_name': '名称',
            'change_pct': '涨跌幅',
        }
        
        # Create a mapping dictionary for columns that need to be renamed
        actual_mapping = {
            col: common_mappings[col.lower()] 
            for col in stock_data.columns 
            if col.lower() in common_mappings and col not in expected_columns
        }
        
        # Apply the mapping if any
        if actual_mapping:
            stock_data = stock_data.rename(columns=actual_mapping)
        
        # Efficiently add missing columns
        missing_columns = set(expected_columns) - set(stock_data.columns)
        if missing_columns:
            for col in missing_columns:
                stock_data[col] = pd.NA
                
        return stock_data
    
    def _try_data_sources(self, 
                         sources: List[Dict[str, Any]], 
                         args: Tuple = None, 
                         cache_path: str = None,
                         max_attempts: int = 0,  # 0 means retry indefinitely
                         retry_delay: int = 10) -> Optional[pd.DataFrame]:
        """
        Try multiple data sources in sequence until one succeeds
        
        Args:
            sources: List of data source definitions with 'name' and 'func' keys
            args: Arguments to pass to the data source function
            cache_path: Path to save cache if successful
            max_attempts: Maximum number of retry attempts (0 = infinite)
            retry_delay: Seconds to wait between retry attempts
            
        Returns:
            DataFrame with stock data or None if all sources fail
        """
        args = args or tuple()
        attempt = 0
        
        while True:
            # Try each source in sequence
            for source in sources:
                try:
                    logging.info(f"Fetching data using {source['name']}...")
                    # Call the function with the provided arguments
                    stock_data = source["func"](*args) if args else source["func"]()
                    
                    if stock_data is not None and not stock_data.empty:
                        # Normalize the data
                        stock_data = self._normalize_stock_data(stock_data)
                        
                        # Save to cache if a cache path is provided
                        if cache_path:
                            self.cache_manager.save_cache(cache_path, stock_data)
                            
                        logging.info(f"✅ Successfully fetched data with {source['name']}")
                        return stock_data
                    
                    logging.warning(f"{source['name']} returned empty data, trying next source...")
                except Exception as e:
                    logging.warning(f"Error with {source['name']}: {e}, trying next source...")
            
            # Increment attempt counter
            attempt += 1
            
            # Check if we've reached the maximum number of attempts
            if max_attempts > 0 and attempt >= max_attempts:
                logging.error(f"❌ All data sources failed after {attempt} attempts")
                return None
                
            # If we get here, all sources failed in this attempt - wait before retrying
            logging.warning(f"All data sources failed, retrying in {retry_delay} seconds... (attempt {attempt})")
            time.sleep(retry_delay)

    def _check_disk_cache(self, cache_path: str, force_refresh: bool = False, cache_time: int = 120) -> Optional[pd.DataFrame]:
        """
        Check if data exists in disk cache
        
        Args:
            cache_path: Path to the cache file
            force_refresh: Whether to force refresh the cache
            cache_time: Time in seconds that the cache is valid (default: 120 seconds/2 minutes)
            
        Returns:
            DataFrame from cache or None if cache doesn't exist or is invalid
        """
        if force_refresh:
            log_with_location('info', f"Force refresh requested - skipping disk cache check")
            return None
            
        cached_data = self.cache_manager.load_cache(cache_path, cache_time=cache_time)  # 2 minutes cache TTL
        if cached_data is not None:
            log_with_location('info', f"Valid disk cache found (age < {cache_time}s) - using cached data")
            return pd.DataFrame(cached_data)
        else:
            log_with_location('info', f"No valid disk cache found (missing or age > {cache_time}s)")
            return None
    
    @retry_on_failure(max_retries=3, delay=2)
    def get_realtime_data(self, symbol: Optional[str] = None, force_refresh: bool = False) -> Optional[pd.DataFrame]:
        """
        Get realtime stock data with intelligent caching and fallback
        
        Args:
            symbol: Specific stock symbol to fetch, or None for all stocks
            force_refresh: Whether to force refresh the cache
            
        Returns:
            DataFrame with realtime stock data
        """
        current_time = time.time()
        cache_expired = (current_time - self._last_fetch_time) > self._cache_ttl
        
        # Determine if we need to refresh the data
        need_refresh = (
            force_refresh or 
            cache_expired or 
            self._all_stocks_data is None
        )
        
        # Refresh data if needed
        if need_refresh:
            if force_refresh:
                log_with_location('info', "Force refresh requested - fetching fresh data")
            elif cache_expired:
                log_with_location('info', f"Cache expired ({current_time - self._last_fetch_time:.1f}s > {self._cache_ttl}s) - fetching fresh data")
            else:
                log_with_location('info', "In-memory cache is empty - fetching data")
                
            self._all_stocks_data = self._fetch_all_stocks_data(force_refresh=force_refresh)
            self._last_fetch_time = current_time
        else:
            log_with_location('info', "Using in-memory cache for realtime data - no disk or API access needed")
        
        # If we have no data after potential refresh, return None
        if self._all_stocks_data is None or self._all_stocks_data.empty:
            log_with_location('warning', "No stock data available")
            return None
            
        # Return all stocks data if no specific symbol requested
        if symbol is None:
            return self._all_stocks_data
        
        # Try to find the symbol in the all-stocks data
        if '代码' in self._all_stocks_data.columns:
            # First try exact match
            result = self._all_stocks_data[self._all_stocks_data['代码'] == symbol]
            if not result.empty:
                log_with_location('info', f"Found data for {symbol} in stock data (exact match)")
                return result
            
            # If not found, try matching as suffix (for codes with prefixes like 'bj430017')
            result = self._all_stocks_data[self._all_stocks_data['代码'].str.endswith(symbol)]
            if not result.empty:
                log_with_location('info', f"Found data for {symbol} in stock data (suffix match)")
                return result
        
        # Symbol not found
        log_with_location('warning', f"Symbol {symbol} not found in all-stocks data")
        return None
    
    def _fetch_all_stocks_data(self, force_refresh: bool = False) -> Optional[pd.DataFrame]:
        """
        Fetch data for all stocks with caching
        
        Args:
            force_refresh: Whether to force refresh the cache
            
        Returns:
            DataFrame with all stocks data or None if fetching fails
        """
        # Get cache path for all stocks data
        cache_path = self.cache_manager.get_cache_path('realtime', 'all')
        
        # Check disk cache first - use 120 seconds (2 minutes) TTL
        cached_data = self._check_disk_cache(cache_path, force_refresh, cache_time=120)
        if cached_data is not None:
            log_with_location('info', "Using cached realtime data - no API call needed")
            return cached_data
        
        if force_refresh:
            log_with_location('info', "Proceeding with API call due to force refresh request")
        else:
            log_with_location('warning', "Cache miss or expired for realtime data - making API call")
        
        # Try all available data sources with continuous retry every 10 seconds
        return self._try_data_sources(self._all_stocks_sources, cache_path=cache_path, 
                                     max_attempts=0, retry_delay=10)
