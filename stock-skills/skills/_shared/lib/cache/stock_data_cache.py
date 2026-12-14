import os
import json
import time
import logging
from typing import Optional, Dict, Any, List
import pandas as pd
from datetime import datetime, timedelta

logger = logging.getLogger(__name__)

class StockDataCache:
    """Specialized cache for stock data with pandas DataFrame support."""
    
    def __init__(self, cache_dir: str = '/tmp/stock_data_cache'):
        """
        Initialize stock data cache.
        
        Args:
            cache_dir: Directory to store cache files
        """
        self.cache_dir = cache_dir
        self.cache_stats = {'hits': 0, 'misses': 0}
        os.makedirs(cache_dir, exist_ok=True)
        
    def _get_cache_path(self, key: str) -> str:
        """Get cache file path for a given key."""
        safe_key = key.replace('/', '_').replace('\\', '_')
        return os.path.join(self.cache_dir, f"{safe_key}.json")
        
    def set(self, key: str, data: Any, ttl: int = 3600) -> None:
        """
        Store data in cache with TTL.
        
        Args:
            key: Cache key
            data: Data to store (can be DataFrame, dict, list, etc.)
            ttl: Time to live in seconds
        """
        try:
            cache_path = self._get_cache_path(key)
            
            # Convert DataFrame to dict for JSON serialization
            if isinstance(data, pd.DataFrame):
                cache_data = {
                    'type': 'dataframe',
                    'data': data.to_dict('records'),
                    'index': data.index.tolist(),
                    'columns': data.columns.tolist()
                }
            else:
                cache_data = {
                    'type': 'other',
                    'data': data
                }
                
            cache_entry = {
                'timestamp': time.time(),
                'ttl': ttl,
                'cache_data': cache_data
            }
            
            with open(cache_path, 'w', encoding='utf-8') as f:
                json.dump(cache_entry, f, ensure_ascii=False, indent=2, default=str)
                
            logger.debug(f"Cached data for key: {key}")
            
        except Exception as e:
            logger.error(f"Failed to cache data for key {key}: {e}")
            
    def get(self, key: str) -> Optional[Any]:
        """
        Retrieve data from cache.
        
        Args:
            key: Cache key
            
        Returns:
            Cached data if valid, None otherwise
        """
        try:
            cache_path = self._get_cache_path(key)
            
            if not os.path.exists(cache_path):
                self.cache_stats['misses'] += 1
                return None
                
            with open(cache_path, 'r', encoding='utf-8') as f:
                cache_entry = json.load(f)
                
            # Check if cache is expired
            age = time.time() - cache_entry['timestamp']
            if age > cache_entry['ttl']:
                logger.debug(f"Cache expired for key: {key} (age: {age:.1f}s)")
                self.cache_stats['misses'] += 1
                return None
                
            cache_data = cache_entry['cache_data']
            
            # Reconstruct DataFrame if needed
            if cache_data['type'] == 'dataframe':
                df = pd.DataFrame(cache_data['data'])
                if cache_data['columns']:
                    df.columns = cache_data['columns']
                self.cache_stats['hits'] += 1
                return df
            else:
                self.cache_stats['hits'] += 1
                return cache_data['data']
                
        except Exception as e:
            logger.error(f"Failed to retrieve cache for key {key}: {e}")
            self.cache_stats['misses'] += 1
            return None
            
    def delete(self, key: str) -> bool:
        """
        Delete cached data for a key.
        
        Args:
            key: Cache key
            
        Returns:
            True if deleted, False otherwise
        """
        try:
            cache_path = self._get_cache_path(key)
            if os.path.exists(cache_path):
                os.remove(cache_path)
                logger.debug(f"Deleted cache for key: {key}")
                return True
            return False
        except Exception as e:
            logger.error(f"Failed to delete cache for key {key}: {e}")
            return False
            
    def clear_all(self) -> int:
        """
        Clear all cached data.
        
        Returns:
            Number of files deleted
        """
        deleted_count = 0
        try:
            for filename in os.listdir(self.cache_dir):
                if filename.endswith('.json'):
                    file_path = os.path.join(self.cache_dir, filename)
                    os.remove(file_path)
                    deleted_count += 1
            logger.info(f"Cleared {deleted_count} cache files")
        except Exception as e:
            logger.error(f"Failed to clear all cache: {e}")
        return deleted_count
        
    def get_stats(self) -> Dict[str, int]:
        """Get cache statistics."""
        return self.cache_stats.copy()
        
    def list_keys(self) -> List[str]:
        """List all cached keys."""
        keys = []
        try:
            for filename in os.listdir(self.cache_dir):
                if filename.endswith('.json'):
                    key = filename[:-5]  # Remove .json extension
                    keys.append(key)
        except Exception as e:
            logger.error(f"Failed to list cache keys: {e}")
        return keys
    
    def get_stock_info(self, symbol: str) -> Optional[Dict[str, Any]]:
        """
        Get cached stock info for a symbol.
        
        Args:
            symbol: Stock symbol
            
        Returns:
            Stock info dict if cached, None otherwise
        """
        cache_key = f"stock_info_{symbol}"
        return self.get(cache_key)
    
    def set_stock_info(self, symbol: str, info: Dict[str, Any], ttl: int = 3600) -> None:
        """
        Cache stock info for a symbol.
        
        Args:
            symbol: Stock symbol
            info: Stock info dictionary
            ttl: Time to live in seconds
        """
        cache_key = f"stock_info_{symbol}"
        self.set(cache_key, info, ttl)
    
    def get_stock_indicators(self, symbol: str) -> Optional[Dict[str, Any]]:
        """
        Get cached stock indicators for a symbol.
        
        Args:
            symbol: Stock symbol
            
        Returns:
            Stock indicators dict if cached, None otherwise
        """
        cache_key = f"stock_indicators_{symbol}"
        return self.get(cache_key)
    
    def set_stock_indicators(self, symbol: str, indicators: Dict[str, Any], ttl: int = 3600) -> None:
        """
        Cache stock indicators for a symbol.
        
        Args:
            symbol: Stock symbol
            indicators: Stock indicators dictionary
            ttl: Time to live in seconds
        """
        cache_key = f"stock_indicators_{symbol}"
        self.set(cache_key, indicators, ttl)
