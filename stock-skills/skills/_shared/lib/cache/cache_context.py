import threading
from typing import Optional
from .cache_manager import CacheManager as RealCacheManager

class CacheContext:
    """Thread-safe singleton context for managing cache instances."""

    _instance = None
    _lock = threading.Lock()
    _local = threading.local()

    def __new__(cls):
        if cls._instance is None:
            with cls._lock:
                if cls._instance is None:
                    cls._instance = super().__new__(cls)
        return cls._instance

    def __init__(self):
        if not hasattr(self, '_initialized'):
            self._cache_managers = {}
            self._initialized = True

    @classmethod
    def get_instance(cls) -> 'CacheContext':
        """Get singleton instance of CacheContext."""
        return cls()

    def get_cache_manager(self, cache_dir: str = '/tmp/stock_cache') -> RealCacheManager:
        """
        Get or create a cache manager for the specified directory.

        Args:
            cache_dir: Cache directory path

        Returns:
            CacheManager instance
        """
        if cache_dir not in self._cache_managers:
            with self._lock:
                if cache_dir not in self._cache_managers:
                    self._cache_managers[cache_dir] = RealCacheManager(cache_dir)
        return self._cache_managers[cache_dir]

    def clear_all_caches(self) -> None:
        """Clear all managed caches."""
        with self._lock:
            for cache_manager in self._cache_managers.values():
                cache_manager.clear_cache()

# For backward compatibility, provide direct access to CacheManager
# This allows imports like "from ..cache.cache_context import CacheManager"
class CacheManagerSingleton:
    """Singleton wrapper for CacheManager to maintain compatibility."""

    _instance = None
    _lock = threading.Lock()

    @classmethod
    def get_instance(cls, cache_dir: str = '/tmp/stock_cache') -> RealCacheManager:
        """Get singleton CacheManager instance."""
        context = CacheContext.get_instance()
        return context.get_cache_manager(cache_dir)

# Alias for easier import
CacheManager = CacheManagerSingleton
