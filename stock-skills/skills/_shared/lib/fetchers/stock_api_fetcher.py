import logging
import time
import pandas as pd
from typing import Optional, Dict, Any, List, Union
from datetime import datetime, timedelta
import os
import threading
import json

from ..cache.cache_context import CacheManager
from ..utils.api_utils import retry_on_failure

class StockAPIFetcher:
    """
    Centralized utility for fetching stock data with optimized API calls and caching
    """
    
    # Singleton instance
    _instance = None
    _lock = threading.Lock()
    
    @classmethod
    def get_instance(cls):
        """Get or create the singleton instance"""
        with cls._lock:
            if cls._instance is None:
                cls._instance = StockAPIFetcher()
            return cls._instance
    
    def __init__(self):
        """Initialize the fetcher with caching and rate limiting"""
        self.logger = logging.getLogger(__name__)
        self.cache_manager = CacheManager.get_instance()
        self.api_call_timestamps = []
        self.max_calls_per_minute = 30  # Default API rate limit
        self.min_call_interval = 0.5  # Minimum seconds between calls
        self.last_call_time = 0
        
    def _rate_limit(self):
        """Implement rate limiting for API calls"""
        # Clean up old timestamps
        now = time.time()
        self.api_call_timestamps = [t for t in self.api_call_timestamps if now - t < 60]
        
        # Check if we're exceeding the rate limit
        if len(self.api_call_timestamps) >= self.max_calls_per_minute:
            # Wait until we can make another call
            oldest_timestamp = min(self.api_call_timestamps)
            sleep_time = max(0, 60 - (now - oldest_timestamp))
            if sleep_time > 0:
                self.logger.warning(f"API rate limit reached. Waiting {sleep_time:.2f} seconds...")
                time.sleep(sleep_time)
        
        # Ensure minimum interval between calls
        time_since_last_call = now - self.last_call_time
        if time_since_last_call < self.min_call_interval:
            sleep_time = self.min_call_interval - time_since_last_call
            time.sleep(sleep_time)
            
        # Record this call
        self.last_call_time = time.time()
        self.api_call_timestamps.append(self.last_call_time)
    
    @retry_on_failure(max_retries=3, delay=2)
    def fetch_stock_data(self, symbol: str, data_type: str = 'historical', 
                        force_refresh: bool = False) -> Optional[pd.DataFrame]:
        """
        Fetch stock data with optimized caching and API calls
        
        Args:
            symbol: Stock symbol
            data_type: Type of data ('historical' or 'realtime')
            force_refresh: Whether to bypass cache and force a refresh
            
        Returns:
            DataFrame with stock data or None if not available
        """
        # Early exit for empty symbol
        if not symbol:
            self.logger.warning("Cannot fetch data: No symbol provided")
            return None
            
        # Use the cache context manager to handle cache maintenance
        with self.cache_manager.cache_context() as cache:
            # Check memory cache first if not forcing refresh
            if not force_refresh:
                cached_data = cache.get_stock_price_data(symbol, data_type)
                if cached_data is not None:
                    self.logger.info(f"Memory cache hit for {symbol} ({data_type})")
                    return cached_data
            
            # We need to fetch from the API
            self.logger.info(f"Fetching {data_type} data for {symbol} from API...")
            
            # Apply rate limiting before making API call
            self._rate_limit()
            
            # Import here to avoid circular imports
            from ..stock_fetcher import StockFetcher
            fetcher = StockFetcher()
            
            try:
                # Fetch from API
                if data_type == 'historical':
                    data = fetcher.get_historical_data(symbol, None, None, force_refresh=force_refresh)
                else:  # realtime
                    data = fetcher.get_realtime_data(symbol, force_refresh=force_refresh)
                
                # Store in cache if successful
                if data is not None and not data.empty:
                    self.logger.info(f"Successfully fetched {data_type} data for {symbol}")
                    cache.set_stock_price_data(symbol, data, data_type)
                    return data
                else:
                    self.logger.warning(f"No {data_type} data found for {symbol}")
                    return None
                    
            except Exception as e:
                self.logger.error(f"Error fetching {data_type} data for {symbol}: {str(e)}")
                return None
    
    def fetch_multiple_stocks(self, symbols: List[str], data_type: str = 'historical', 
                             force_refresh: bool = False) -> Dict[str, pd.DataFrame]:
        """
        Fetch data for multiple stocks with optimized parallel fetching
        
        Args:
            symbols: List of stock symbols
            data_type: Type of data ('historical' or 'realtime')
            force_refresh: Whether to bypass cache and force a refresh
            
        Returns:
            Dictionary mapping symbols to their data DataFrames
        """
        results = {}
        
        # Process symbols in batches to avoid overwhelming the API
        batch_size = 5
        for i in range(0, len(symbols), batch_size):
            batch = symbols[i:i+batch_size]
            self.logger.info(f"Processing batch {i//batch_size + 1}/{(len(symbols)-1)//batch_size + 1} " +
                            f"({len(batch)} symbols)")
            
            for symbol in batch:
                data = self.fetch_stock_data(symbol, data_type, force_refresh)
                if data is not None:
                    results[symbol] = data
                    
                # Small delay between symbols in the same batch
                time.sleep(0.2)
                
            # Longer delay between batches
            if i + batch_size < len(symbols):
                time.sleep(1)
                
        return results
