import os
import json
import time
import logging
from typing import Optional, Dict, Any
import hashlib
import pandas as pd

logger = logging.getLogger(__name__)

class CacheManager:
    """Manages file-based caching for stock data with configurable expiration times."""
    
    def __init__(self, cache_dir: str = '/tmp/stock_cache'):
        """
        Initialize cache manager.
        
        Args:
            cache_dir: Directory to store cache files
        """
        self.cache_dir = cache_dir
        self.cache_stats = {'hits': 0, 'misses': 0, 'partial_hits': 0}
        os.makedirs(cache_dir, exist_ok=True)
        
    def get_cache_path(self, method: str, params: str, stock_code: Optional[str] = None) -> str:
        """
        Generate cache file path based on method and parameters.

        Args:
            method: API method name
            params: Serialized parameters
            stock_code: Optional stock code to organize cache by stock

        Returns:
            Cache file path
        """
        # Create a hash of method and params for filename
        cache_key = f"{method}_{params}"
        cache_hash = hashlib.md5(cache_key.encode()).hexdigest()

        # If stock_code provided, organize cache by stock
        if stock_code:
            stock_cache_dir = os.path.join(self.cache_dir, stock_code)
            os.makedirs(stock_cache_dir, exist_ok=True)
            return os.path.join(stock_cache_dir, f"{method}_{cache_hash}.json")

        return os.path.join(self.cache_dir, f"{method}_{cache_hash}.json")
        
    def save_cache(self, cache_path: str, data: Any) -> None:
        """
        Save data to cache file.
        
        Args:
            cache_path: Path to cache file
            data: Data to cache (can be DataFrame, dict, list, etc.)
        """
        try:
            # Handle DataFrame serialization
            if isinstance(data, pd.DataFrame):
                serializable_data = {
                    'type': 'dataframe',
                    'data': data.to_dict('records'),
                    'index': data.index.tolist(),
                    'columns': data.columns.tolist()
                }
            else:
                serializable_data = {
                    'type': 'other',
                    'data': data
                }
                
            cache_data = {
                'timestamp': time.time(),
                'data': serializable_data
            }
            with open(cache_path, 'w', encoding='utf-8') as f:
                json.dump(cache_data, f, ensure_ascii=False, indent=2, default=str)
            logger.debug(f"Saved cache to {cache_path}")
        except Exception as e:
            logger.error(f"Failed to save cache to {cache_path}: {e}")
            
    def load_cache(self, cache_path: str, cache_time: int = 86400, force_refresh: bool = False) -> Optional[Any]:
        """
        Load data from cache file if not expired.
        
        Args:
            cache_path: Path to cache file
            cache_time: Cache expiration time in seconds
            force_refresh: Force refresh even if cache exists
            
        Returns:
            Cached data if valid, None otherwise
        """
        if force_refresh:
            self.cache_stats['misses'] += 1
            return None
            
        try:
            if not os.path.exists(cache_path):
                self.cache_stats['misses'] += 1
                return None
                
            with open(cache_path, 'r', encoding='utf-8') as f:
                cache_data = json.load(f)
                
            # Check if cache is expired
            cache_age = time.time() - cache_data['timestamp']
            if cache_age > cache_time:
                logger.debug(f"Cache expired: {cache_path} (age: {cache_age:.1f}s)")
                self.cache_stats['misses'] += 1
                return None
                
            logger.debug(f"Cache hit: {cache_path} (age: {cache_age:.1f}s)")
            self.cache_stats['hits'] += 1
            
            # Handle DataFrame reconstruction
            data = cache_data['data']
            if isinstance(data, dict) and data.get('type') == 'dataframe':
                df = pd.DataFrame(data['data'])
                if data.get('columns'):
                    df.columns = data['columns']
                return df
            elif isinstance(data, dict) and data.get('type') == 'other':
                return data['data']
            else:
                # Legacy format compatibility
                return data
            
        except Exception as e:
            logger.error(f"Failed to load cache from {cache_path}: {e}")
            self.cache_stats['misses'] += 1
            return None
            
    def clear_cache(self, pattern: Optional[str] = None, stock_code: Optional[str] = None) -> int:
        """
        Clear cache files matching pattern.

        Args:
            pattern: File pattern to match (None for all files)
            stock_code: Optional stock code to clear cache for specific stock

        Returns:
            Number of files deleted
        """
        deleted_count = 0
        try:
            # If stock_code provided, clear only that stock's cache
            if stock_code:
                stock_cache_dir = os.path.join(self.cache_dir, stock_code)
                if os.path.exists(stock_cache_dir):
                    for filename in os.listdir(stock_cache_dir):
                        if filename.endswith('.json'):
                            if pattern is None or pattern in filename:
                                file_path = os.path.join(stock_cache_dir, filename)
                                os.remove(file_path)
                                deleted_count += 1
                logger.info(f"Cleared {deleted_count} cache files for stock {stock_code}")
                return deleted_count

            # Clear cache from all stocks and root
            for root, dirs, files in os.walk(self.cache_dir):
                for filename in files:
                    if filename.endswith('.json'):
                        if pattern is None or pattern in filename:
                            file_path = os.path.join(root, filename)
                            os.remove(file_path)
                            deleted_count += 1
            logger.info(f"Cleared {deleted_count} cache files")
        except Exception as e:
            logger.error(f"Failed to clear cache: {e}")
        return deleted_count
        
    def get_cache_status(self) -> Dict[str, int]:
        """Return cache statistics."""
        return self.cache_stats.copy()
        
    def reset_stats(self) -> None:
        """Reset cache statistics."""
        self.cache_stats = {'hits': 0, 'misses': 0, 'partial_hits': 0}
