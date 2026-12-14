"""Comprehensive tests for the cache system including CacheManager and StockDataCache."""
import pytest
import pandas as pd
import numpy as np
import os
import json
import tempfile
import shutil
import time
from datetime import datetime, timedelta
import sys

sys.path.insert(0, os.path.join(os.path.dirname(__file__), ".."))

from lib.cache.cache_manager import CacheManager as CacheManagerClass
from lib.cache.stock_data_cache import StockDataCache
from lib.cache.cache_context import CacheContext


class TestCacheManager:
    """Test CacheManager functionality."""

    @pytest.fixture
    def temp_cache_dir(self):
        """Create a temporary cache directory."""
        temp_dir = tempfile.mkdtemp()
        yield temp_dir
        shutil.rmtree(temp_dir)

    def test_initialization(self, temp_cache_dir):
        """Test CacheManager initialization."""
        manager = CacheManagerClass(temp_cache_dir)
        assert manager.cache_dir == temp_cache_dir
        assert os.path.exists(temp_cache_dir)

    def test_get_cache_path_without_stock_code(self, temp_cache_dir):
        """Test cache path generation without stock code."""
        manager = CacheManagerClass(temp_cache_dir)
        path = manager.get_cache_path('historical', '600000_2024-01-01_2024-01-31')

        assert temp_cache_dir in path
        assert path.endswith('.json')
        assert '600000_2024-01-01_2024-01-31' not in path  # MD5 hash used instead

    def test_get_cache_path_with_stock_code(self, temp_cache_dir):
        """Test cache path generation with stock code."""
        manager = CacheManagerClass(temp_cache_dir)
        path = manager.get_cache_path('historical', '2024-01-01_2024-01-31', stock_code='600000')

        assert temp_cache_dir in path
        assert '600000' in path
        assert path.endswith('.json')
        # Verify stock code is in a subdirectory
        assert f'{temp_cache_dir}/600000' in path

    def test_save_and_load_dataframe(self, temp_cache_dir):
        """Test saving and loading a DataFrame cache."""
        manager = CacheManagerClass(temp_cache_dir)

        # Create sample data
        df = pd.DataFrame({
            'date': ['2024-01-01', '2024-01-02', '2024-01-03'],
            'close': [100.0, 101.5, 102.3],
            'volume': [1000, 1100, 1200]
        })

        cache_path = manager.get_cache_path('test', 'data', stock_code='600000')

        # Save cache
        manager.save_cache(cache_path, df)
        assert os.path.exists(cache_path)

        # Load cache
        loaded = manager.load_cache(cache_path)
        assert loaded is not None
        assert len(loaded) == 3
        assert list(loaded.columns) == ['date', 'close', 'volume']

    def test_save_and_load_dict(self, temp_cache_dir):
        """Test saving and loading a dictionary cache."""
        manager = CacheManagerClass(temp_cache_dir)

        data = {'symbol': '600000', 'name': 'Test Stock', 'price': 100.0}
        cache_path = manager.get_cache_path('info', '600000', stock_code='600000')

        # Save cache
        manager.save_cache(cache_path, data)
        assert os.path.exists(cache_path)

        # Load cache
        loaded = manager.load_cache(cache_path)
        assert loaded == data

    def test_cache_expiration(self, temp_cache_dir):
        """Test cache expiration logic."""
        manager = CacheManagerClass(temp_cache_dir)

        df = pd.DataFrame({'close': [100, 101]})
        cache_path = manager.get_cache_path('test', 'data', stock_code='600000')

        # Save cache
        manager.save_cache(cache_path, df)

        # Load with valid TTL - should work
        loaded = manager.load_cache(cache_path, cache_time=3600)
        assert loaded is not None

        # Modify the cached timestamp directly in the JSON file to simulate expiration
        with open(cache_path, 'r') as f:
            cache_data = json.load(f)

        # Set timestamp to 24 hours ago
        old_timestamp = time.time() - 86400
        cache_data['timestamp'] = old_timestamp

        with open(cache_path, 'w') as f:
            json.dump(cache_data, f)

        # Try to load expired cache (with 3600 second TTL)
        loaded = manager.load_cache(cache_path, cache_time=3600)
        assert loaded is None

    def test_force_refresh(self, temp_cache_dir):
        """Test force refresh bypass."""
        manager = CacheManagerClass(temp_cache_dir)

        df = pd.DataFrame({'close': [100, 101]})
        cache_path = manager.get_cache_path('test', 'data', stock_code='600000')

        # Save cache
        manager.save_cache(cache_path, df)

        # Load with force refresh
        loaded = manager.load_cache(cache_path, force_refresh=True)
        assert loaded is None  # Should return None with force_refresh

    def test_clear_cache_all(self, temp_cache_dir):
        """Test clearing all cache files."""
        manager = CacheManagerClass(temp_cache_dir)

        # Create multiple cache files
        paths = []
        for i in range(3):
            df = pd.DataFrame({'data': [i]})
            path = manager.get_cache_path('test', f'data_{i}', stock_code=f'60000{i}')
            manager.save_cache(path, df)
            paths.append(path)

        # Clear all cache
        deleted = manager.clear_cache()
        assert deleted == 3

        # Verify all files are deleted
        for path in paths:
            assert not os.path.exists(path)

    def test_clear_cache_by_stock_code(self, temp_cache_dir):
        """Test clearing cache for specific stock."""
        manager = CacheManagerClass(temp_cache_dir)

        # Create cache files for different stocks
        df1 = pd.DataFrame({'data': [1]})
        df2 = pd.DataFrame({'data': [2]})

        path1 = manager.get_cache_path('test', 'data', stock_code='600000')
        path2 = manager.get_cache_path('test', 'data', stock_code='600001')

        manager.save_cache(path1, df1)
        manager.save_cache(path2, df2)

        # Clear only 600000
        deleted = manager.clear_cache(stock_code='600000')
        assert deleted == 1

        # Verify 600000 is deleted but 600001 exists
        assert not os.path.exists(path1)
        assert os.path.exists(path2)

    def test_cache_stats(self, temp_cache_dir):
        """Test cache statistics tracking."""
        manager = CacheManagerClass(temp_cache_dir)

        df = pd.DataFrame({'close': [100, 101]})
        cache_path = manager.get_cache_path('test', 'data', stock_code='600000')
        manager.save_cache(cache_path, df)

        # Simulate cache hits and misses
        manager.load_cache(cache_path)  # Hit
        manager.load_cache(cache_path)  # Hit
        manager.load_cache('nonexistent')  # Miss

        stats = manager.get_cache_status()
        assert stats['hits'] >= 2
        assert stats['misses'] >= 1

    def test_invalid_cache_file_handling(self, temp_cache_dir):
        """Test handling of corrupted cache files."""
        manager = CacheManagerClass(temp_cache_dir)

        cache_path = os.path.join(temp_cache_dir, '600000', 'corrupted.json')
        os.makedirs(os.path.dirname(cache_path), exist_ok=True)

        # Write invalid JSON
        with open(cache_path, 'w') as f:
            f.write('{ invalid json')

        # Should handle gracefully
        loaded = manager.load_cache(cache_path)
        assert loaded is None


class TestStockDataCache:
    """Test StockDataCache functionality."""

    def test_initialization(self):
        """Test StockDataCache initialization."""
        cache = StockDataCache()
        assert cache is not None

    def test_set_and_get_data(self):
        """Test setting and getting cache data."""
        cache = StockDataCache()

        data = pd.DataFrame({'close': [100, 101]})
        cache.set('test_key', data)

        retrieved = cache.get('test_key')
        assert retrieved is not None
        assert len(retrieved) == 2

    def test_ttl_expiration(self):
        """Test TTL-based expiration."""
        cache = StockDataCache()

        data = pd.DataFrame({'close': [100, 101]})
        cache.set('test_key', data, ttl=1)  # 1 second TTL

        # Should be available immediately
        assert cache.get('test_key') is not None

        # Wait for expiration
        time.sleep(1.1)

        # Should be expired
        assert cache.get('test_key') is None

    def test_set_stock_info(self):
        """Test setting stock info."""
        cache = StockDataCache()

        info = {'symbol': '600000', 'name': 'Test Stock'}
        cache.set_stock_info('600000', info)

        retrieved = cache.get_stock_info('600000')
        assert retrieved == info

    def test_set_stock_indicators(self):
        """Test setting stock indicators."""
        cache = StockDataCache()

        indicators = {'rsi': 65, 'macd': 0.5}
        cache.set_stock_indicators('600000', indicators)

        retrieved = cache.get_stock_indicators('600000')
        assert retrieved == indicators


class TestCacheContext:
    """Test CacheContext singleton functionality."""

    def test_singleton_pattern(self):
        """Test that CacheContext follows singleton pattern."""
        ctx1 = CacheContext()
        ctx2 = CacheContext()
        assert ctx1 is ctx2

    def test_get_cache_manager_with_valid_dir(self):
        """Test getting cache manager from context with valid directory."""
        ctx = CacheContext()
        # Create a valid temp directory
        temp_dir = tempfile.mkdtemp()
        try:
            manager = ctx.get_cache_manager(temp_dir)
            # Should return a CacheManager instance
            assert manager is not None
            assert hasattr(manager, 'get_cache_path')
            assert hasattr(manager, 'save_cache')
            assert hasattr(manager, 'load_cache')
        finally:
            shutil.rmtree(temp_dir)

    def test_multiple_cache_managers_isolation(self):
        """Test that different cache managers are isolated."""
        ctx = CacheContext()

        temp_dir1 = tempfile.mkdtemp()
        temp_dir2 = tempfile.mkdtemp()

        try:
            manager1 = ctx.get_cache_manager(temp_dir1)
            manager2 = ctx.get_cache_manager(temp_dir2)

            # Different managers for different directories
            assert manager1.cache_dir == temp_dir1
            assert manager2.cache_dir == temp_dir2
            assert manager1 is not manager2
        finally:
            shutil.rmtree(temp_dir1)
            shutil.rmtree(temp_dir2)


class TestCacheIntegration:
    """Integration tests for cache system."""

    @pytest.fixture
    def temp_cache_dir(self):
        """Create a temporary cache directory."""
        temp_dir = tempfile.mkdtemp()
        yield temp_dir
        shutil.rmtree(temp_dir)

    def test_multiple_stock_cache_organization(self, temp_cache_dir):
        """Test cache organization with multiple stocks."""
        manager = CacheManagerClass(temp_cache_dir)

        stocks = ['600000', '600001', '600002']

        for stock in stocks:
            df = pd.DataFrame({
                'date': ['2024-01-01', '2024-01-02'],
                'close': [100 + float(stock[-1]), 101 + float(stock[-1])]
            })
            path = manager.get_cache_path('historical', f'{stock}_data', stock_code=stock)
            manager.save_cache(path, df)

        # Verify organization
        for stock in stocks:
            stock_dir = os.path.join(temp_cache_dir, stock)
            assert os.path.exists(stock_dir)
            files = os.listdir(stock_dir)
            assert len(files) == 1
            assert files[0].endswith('.json')

    def test_cache_migration_path_expansion(self):
        """Test cache path expansion from ~ to actual path."""
        # This tests that paths are properly expanded
        expanded = os.path.expanduser("~/.cache/stock")
        assert expanded.startswith(os.path.expanduser("~"))
        assert not expanded.startswith("~")


if __name__ == '__main__':
    pytest.main([__file__, '-v'])
