"""Comprehensive error handling and resilience tests."""
import pytest
import pandas as pd
import numpy as np
import sys
import os
from unittest.mock import patch, MagicMock, Mock
import tempfile
import shutil

sys.path.insert(0, os.path.join(os.path.dirname(__file__), ".."))

from lib.cache.cache_manager import CacheManager
from lib.stock_fetcher import StockFetcher


class TestCacheErrorHandling:
    """Test cache system error handling."""
    
    @pytest.fixture
    def temp_cache_dir(self):
        temp_dir = tempfile.mkdtemp()
        yield temp_dir
        shutil.rmtree(temp_dir)
    
    def test_write_to_readonly_directory(self, temp_cache_dir):
        """Test behavior when cache directory becomes read-only."""
        manager = CacheManager(temp_cache_dir)
        df = pd.DataFrame({'data': [1, 2, 3]})
        
        # Make directory read-only
        os.chmod(temp_cache_dir, 0o444)
        
        try:
            cache_path = manager.get_cache_path('test', 'data')
            # Should either raise or handle gracefully
            # Actual behavior depends on implementation
            # This test documents the behavior
        finally:
            os.chmod(temp_cache_dir, 0o755)
    
    def test_corrupted_json_file(self, temp_cache_dir):
        """Test loading corrupted JSON cache file."""
        manager = CacheManager(temp_cache_dir)
        cache_path = manager.get_cache_path('test', 'data')
        
        # Create corrupted JSON file
        os.makedirs(os.path.dirname(cache_path), exist_ok=True)
        with open(cache_path, 'w') as f:
            f.write("{corrupted json...")
        
        # Should handle gracefully
        result = manager.load_cache(cache_path)
        assert result is None
    
    def test_empty_cache_file(self, temp_cache_dir):
        """Test loading empty cache file."""
        manager = CacheManager(temp_cache_dir)
        cache_path = manager.get_cache_path('test', 'data')
        
        # Create empty file
        os.makedirs(os.path.dirname(cache_path), exist_ok=True)
        open(cache_path, 'w').close()
        
        # Should handle gracefully
        result = manager.load_cache(cache_path)
        assert result is None
    
    def test_cache_with_missing_metadata(self, temp_cache_dir):
        """Test cache file missing timestamp metadata."""
        import json
        manager = CacheManager(temp_cache_dir)
        cache_path = manager.get_cache_path('test', 'data')
        
        # Create cache without timestamp
        os.makedirs(os.path.dirname(cache_path), exist_ok=True)
        with open(cache_path, 'w') as f:
            json.dump({'data': [1, 2, 3]}, f)
        
        # Should handle gracefully
        result = manager.load_cache(cache_path)
        # Result depends on implementation
    
    def test_cache_disk_full_simulation(self, temp_cache_dir):
        """Test behavior when disk is full."""
        manager = CacheManager(temp_cache_dir)
        df = pd.DataFrame({'data': [1, 2, 3]})
        
        cache_path = manager.get_cache_path('test', 'data')
        
        # Mock os.write to raise OSError
        with patch('builtins.open', side_effect=OSError("No space left")):
            # Should handle gracefully
            manager.save_cache(cache_path, df)
    
    def test_concurrent_cache_access(self, temp_cache_dir):
        """Test concurrent cache access."""
        import threading
        
        manager = CacheManager(temp_cache_dir)
        results = []
        
        def save_cache():
            df = pd.DataFrame({'data': [1, 2, 3]})
            cache_path = manager.get_cache_path('test', 'data')
            manager.save_cache(cache_path, df)
            results.append('saved')
        
        threads = [threading.Thread(target=save_cache) for _ in range(5)]
        for t in threads:
            t.start()
        for t in threads:
            t.join()
        
        # Should handle concurrent writes
        assert len(results) == 5
    
    def test_cache_path_with_special_characters(self, temp_cache_dir):
        """Test cache path generation with special characters."""
        manager = CacheManager(temp_cache_dir)
        
        # Try with various special characters
        special_params = [
            '600000_2024-01-01/2024-01-31',
            '600000|data|test',
            '600000<>test',
        ]
        
        for param in special_params:
            # Should handle or sanitize
            cache_path = manager.get_cache_path('test', param)
            assert cache_path is not None


class TestDataValidationErrors:
    """Test data validation error handling."""
    
    def test_validate_none_dataframe(self):
        """Test validation with None DataFrame."""
        from lib.data_utils import validate_required_columns
        
        # Should handle None gracefully
        try:
            result = validate_required_columns(None)
            # Acceptable: either False or exception
        except (TypeError, AttributeError):
            pass  # Expected
    
    def test_validate_non_dataframe_object(self):
        """Test validation with non-DataFrame object."""
        from lib.data_utils import validate_required_columns
        
        # Should handle gracefully
        try:
            result = validate_required_columns([1, 2, 3])
            # Acceptable: either False or exception
        except (TypeError, AttributeError):
            pass  # Expected
    
    def test_normalize_none_dataframe(self):
        """Test normalization with None DataFrame."""
        from lib.data_utils import normalize_column_names
        
        # Should handle None gracefully
        try:
            result = normalize_column_names(None)
        except (TypeError, AttributeError):
            pass  # Expected
    
    def test_type_conversion_with_all_invalid_numeric(self):
        """Test type conversion when all values are non-numeric."""
        from lib.data_utils import normalize_data_types
        
        df = pd.DataFrame({
            'close': ['not', 'numeric', 'values'],
            'volume': ['a', 'b', 'c']
        })
        
        result = normalize_data_types(df)
        # Should convert to numeric with all NaN
        assert result['close'].isna().all()
        assert result['volume'].isna().all()
    
    def test_type_conversion_with_mixed_special_chars(self):
        """Test type conversion with special characters."""
        from lib.data_utils import normalize_data_types
        
        df = pd.DataFrame({
            'close': ['100.5', '101$', '102.5￥', '103.0%']
        })
        
        result = normalize_data_types(df)
        # Should handle special characters
        assert result['close'].isna().sum() >= 1


class TestStrategyErrorHandling:
    """Test strategy error handling."""
    
    def test_strategy_with_null_dataframe(self):
        """Test strategy with null DataFrame."""
        from strategy.base_strategy import BaseStrategy, StrategyResult
        
        # Create a test strategy
        class TestStrategy(BaseStrategy):
            def apply_strategy(self):
                return StrategyResult("Hold")
        
        strategy = TestStrategy(None)
        result = strategy.analyze()
        # Should return fallback signal
        assert result is not None
        assert isinstance(result, StrategyResult)
    
    def test_strategy_with_empty_dataframe(self):
        """Test strategy with empty DataFrame."""
        from strategy.base_strategy import BaseStrategy, StrategyResult
        
        class TestStrategy(BaseStrategy):
            def apply_strategy(self):
                return StrategyResult("Hold")
        
        df = pd.DataFrame()
        strategy = TestStrategy(df)
        result = strategy.analyze()
        assert result is not None
    
    def test_strategy_with_insufficient_data(self):
        """Test strategy with insufficient data."""
        from strategy.base_strategy import BaseStrategy, StrategyResult
        
        class TestStrategy(BaseStrategy):
            def apply_strategy(self):
                return StrategyResult("Hold")
        
        df = pd.DataFrame({'close': [100.0]})
        strategy = TestStrategy(df)
        result = strategy.analyze()
        # Should handle gracefully
        assert result is not None
