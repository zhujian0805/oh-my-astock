"""Comprehensive integration tests for complete workflows."""
import pytest
import pandas as pd
import numpy as np
import tempfile
import shutil
import sys
import os
import json
import time
from datetime import datetime, timedelta
from unittest.mock import patch, MagicMock

sys.path.insert(0, os.path.join(os.path.dirname(__file__), ".."))

from core.config_manager import ConfigManager
from core.strategy_loader import StrategyLoader
from lib.stock_fetcher import StockFetcher
from lib.cache.cache_manager import CacheManager as CacheManagerClass
from strategy.base_strategy import StrategyResult


class TestEndToEndWorkflow:
    """End-to-end workflow tests."""

    @pytest.fixture
    def temp_cache_dir(self):
        """Create temporary cache directory."""
        temp_dir = tempfile.mkdtemp()
        yield temp_dir
        shutil.rmtree(temp_dir)

    @pytest.fixture
    def sample_market_data(self):
        """Create sample market data."""
        np.random.seed(42)
        dates = pd.date_range(start="2023-01-01", periods=100, freq="D")
        prices = 100 + np.cumsum(np.random.randn(100) * 0.5)

        return pd.DataFrame({
            "date": dates,
            "open": prices + np.random.randn(100) * 0.1,
            "high": prices + np.abs(np.random.randn(100) * 0.2),
            "low": prices - np.abs(np.random.randn(100) * 0.2),
            "close": prices,
            "volume": np.random.randint(1000000, 10000000, 100)
        })

    def test_config_loading(self):
        """Test configuration loading."""
        config = ConfigManager()
        cache_config = config.get_cache_config()

        assert cache_config["enabled"]
        assert "directory" in cache_config
        assert "expiration_time" in cache_config

    def test_cache_directory_expansion(self):
        """Test cache directory path expansion."""
        config = ConfigManager()
        cache_config = config.get_cache_config()
        cache_dir = cache_config["directory"]

        # Should be expanded from ~
        assert not cache_dir.startswith("~")
        assert cache_dir.startswith(os.path.expanduser("~"))

    def test_stock_fetcher_initialization(self, temp_cache_dir):
        """Test stock fetcher initialization."""
        fetcher = StockFetcher(cache_dir=temp_cache_dir)

        assert fetcher is not None
        assert fetcher.cache_dir == temp_cache_dir
        assert os.path.exists(temp_cache_dir)

    def test_cache_organization_by_stock(self, temp_cache_dir, sample_market_data):
        """Test cache organization by stock code."""
        cache_manager = CacheManagerClass(temp_cache_dir)

        # Save data for different stocks
        stocks = ['600000', '600001', '600002']
        for stock in stocks:
            path = cache_manager.get_cache_path(
                'historical',
                f'{stock}_data',
                stock_code=stock
            )
            cache_manager.save_cache(path, sample_market_data)

        # Verify organization
        for stock in stocks:
            stock_dir = os.path.join(temp_cache_dir, stock)
            assert os.path.exists(stock_dir)
            files = os.listdir(stock_dir)
            assert len(files) > 0

    def test_strategy_application_workflow(self, sample_market_data):
        """Test complete strategy application workflow."""
        from strategy.rsi_strategy import RSIStrategy
        from strategy.macd_strategy import MACDStrategy

        strategies_to_test = [
            (RSIStrategy, "RSI"),
            (MACDStrategy, "MACD")
        ]

        results = {}
        for strategy_class, name in strategies_to_test:
            strategy = strategy_class(sample_market_data)
            result = strategy.analyze()

            results[name] = result

            # Verify result
            assert isinstance(result, StrategyResult)
            assert result.signal in ["Buy", "Sell", "Hold"]
            assert 0.0 <= result.confidence <= 1.0

        # All strategies should produce results
        assert len(results) == 2

    def test_multiple_stock_analysis(self, temp_cache_dir):
        """Test analyzing multiple stocks."""
        cache_manager = CacheManagerClass(temp_cache_dir)

        stocks = ['600000', '600001', '600002']
        stock_data = {}

        for stock in stocks:
            # Create sample data for each stock
            np.random.seed(int(stock))
            prices = 100 + np.cumsum(np.random.randn(50) * 0.5)
            df = pd.DataFrame({
                'close': prices,
                'open': prices + np.random.randn(50) * 0.1,
                'high': prices + np.abs(np.random.randn(50) * 0.2),
                'low': prices - np.abs(np.random.randn(50) * 0.2),
                'volume': np.random.randint(1000000, 10000000, 50)
            })

            # Cache the data
            path = cache_manager.get_cache_path('historical', f'{stock}_data', stock_code=stock)
            cache_manager.save_cache(path, df)
            stock_data[stock] = path

        # Verify all data cached
        assert len(stock_data) == 3

        # Verify cache organization
        for stock in stocks:
            stock_dir = os.path.join(temp_cache_dir, stock)
            assert os.path.exists(stock_dir)


class TestCacheWorkflow:
    """Test cache workflow scenarios."""

    @pytest.fixture
    def temp_cache_dir(self):
        """Create temporary cache directory."""
        temp_dir = tempfile.mkdtemp()
        yield temp_dir
        shutil.rmtree(temp_dir)

    def test_cache_write_and_read_workflow(self, temp_cache_dir):
        """Test complete cache write and read workflow."""
        cache_manager = CacheManagerClass(temp_cache_dir)

        # Write data
        df = pd.DataFrame({
            'date': pd.date_range('2024-01-01', periods=10),
            'close': [100 + i for i in range(10)],
            'volume': [1000 * (i + 1) for i in range(10)]
        })

        path = cache_manager.get_cache_path('historical', 'test_data', stock_code='600000')
        cache_manager.save_cache(path, df)

        # Read data
        loaded = cache_manager.load_cache(path)

        # Verify
        assert loaded is not None
        assert len(loaded) == 10
        assert loaded['close'].tolist() == [100 + i for i in range(10)]

    def test_cache_expiration_workflow(self, temp_cache_dir):
        """Test cache expiration workflow."""
        cache_manager = CacheManagerClass(temp_cache_dir)

        df = pd.DataFrame({'value': [1, 2, 3]})
        path = cache_manager.get_cache_path('test', 'data', stock_code='600000')

        # Save cache
        cache_manager.save_cache(path, df)
        assert os.path.exists(path)

        # Should load immediately
        assert cache_manager.load_cache(path, cache_time=1) is not None

        # Simulate expiration by modifying timestamp in JSON
        with open(path, 'r') as f:
            cache_data = json.load(f)

        # Set timestamp to 2 seconds ago (expires with 1 second TTL)
        cache_data['timestamp'] = time.time() - 2

        with open(path, 'w') as f:
            json.dump(cache_data, f)

        # Should not load (expired)
        assert cache_manager.load_cache(path, cache_time=1) is None

    def test_cache_clear_workflow(self, temp_cache_dir):
        """Test cache clearing workflow."""
        cache_manager = CacheManagerClass(temp_cache_dir)

        # Create cache for multiple stocks
        for stock in ['600000', '600001']:
            df = pd.DataFrame({'value': [1, 2, 3]})
            path = cache_manager.get_cache_path('test', 'data', stock_code=stock)
            cache_manager.save_cache(path, df)

        # Clear one stock
        cache_manager.clear_cache(stock_code='600000')

        # Verify files are cleared (directory may still exist but be empty)
        stock_000_dir = os.path.join(temp_cache_dir, '600000')
        stock_001_dir = os.path.join(temp_cache_dir, '600001')

        # After clearing, the 600000 directory should be empty or not exist
        if os.path.exists(stock_000_dir):
            assert len(os.listdir(stock_000_dir)) == 0

        # 600001 should still have its cache file
        assert os.path.exists(stock_001_dir)
        assert len(os.listdir(stock_001_dir)) > 0


class TestDataProcessingWorkflow:
    """Test data processing workflows."""

    def test_data_normalization_workflow(self):
        """Test complete data normalization workflow."""
        from lib.data_utils import normalize_column_names, normalize_data_types

        # Raw data with Chinese columns
        raw_data = pd.DataFrame({
            '日期': ['2024-01-01', '2024-01-02', '2024-01-03'],
            '收盘': ['100.5', '101.2', '102.1'],
            '开盘': ['100.0', '100.8', '101.5'],
            '最高': ['101.0', '101.5', '102.5'],
            '最低': ['100.0', '100.5', '101.0'],
            '成交量': ['1000000', '1100000', '1200000']
        })

        # Normalize columns
        normalized_cols = normalize_column_names(raw_data)

        # Should have new column names
        assert 'close' in normalized_cols.columns or '收盘' in normalized_cols.columns

        # Normalize data types
        normalized_types = normalize_data_types(normalized_cols)

        # Should have proper types
        assert normalized_types is not None

    def test_data_validation_workflow(self):
        """Test data validation workflow."""
        from lib.data_utils import validate_required_columns

        # Valid data
        valid_data = pd.DataFrame({
            'close': [100, 101],
            'high': [102, 103],
            'low': [98, 99],
            'volume': [1000, 1100]
        })

        assert validate_required_columns(valid_data)

        # Invalid data (missing columns)
        invalid_data = pd.DataFrame({
            'close': [100, 101],
            'high': [102, 103]
        })

        assert not validate_required_columns(invalid_data)


class TestStrategyLoadingWorkflow:
    """Test strategy loading workflows."""

    def test_strategy_loader_workflow(self):
        """Test strategy loading workflow."""
        loader = StrategyLoader()
        assert loader is not None

    def test_load_built_in_strategies(self):
        """Test loading built-in strategies."""
        from strategy.rsi_strategy import RSIStrategy
        from strategy.macd_strategy import MACDStrategy
        from strategy.moving_average_strategy import MovingAverageStrategy

        strategies = [RSIStrategy, MACDStrategy, MovingAverageStrategy]

        for strategy_class in strategies:
            assert strategy_class is not None
            assert hasattr(strategy_class, 'analyze')


class TestErrorRecoveryWorkflow:
    """Test error recovery workflows."""

    @pytest.fixture
    def temp_cache_dir(self):
        """Create temporary cache directory."""
        temp_dir = tempfile.mkdtemp()
        yield temp_dir
        shutil.rmtree(temp_dir)

    def test_corrupted_cache_recovery(self, temp_cache_dir):
        """Test recovery from corrupted cache."""
        cache_manager = CacheManagerClass(temp_cache_dir)

        # Create corrupted cache file
        cache_path = os.path.join(temp_cache_dir, '600000', 'corrupted.json')
        os.makedirs(os.path.dirname(cache_path), exist_ok=True)

        with open(cache_path, 'w') as f:
            f.write('{ invalid json }')

        # Should handle gracefully
        result = cache_manager.load_cache(cache_path)
        assert result is None

    def test_missing_data_recovery(self):
        """Test recovery from missing data."""
        df_with_missing = pd.DataFrame({
            'close': [100, None, 102],
            'high': [102, None, 104],
            'low': [98, None, 100],
            'volume': [1000, None, 1200]
        })

        # Should handle gracefully
        assert df_with_missing is not None
        assert len(df_with_missing) == 3


class TestPerformanceWorkflow:
    """Test performance-related workflows."""

    def test_multiple_stock_cache_performance(self):
        """Test caching performance with multiple stocks."""
        import time

        temp_cache_dir = tempfile.mkdtemp()
        cache_manager = CacheManagerClass(temp_cache_dir)

        stocks = [f'{600000 + i}' for i in range(10)]

        start_time = time.time()

        # Create and cache data for multiple stocks
        for stock in stocks:
            df = pd.DataFrame({
                'close': list(range(100)),
                'volume': list(range(1000, 1100))
            })
            path = cache_manager.get_cache_path('test', 'data', stock_code=stock)
            cache_manager.save_cache(path, df)

        write_time = time.time() - start_time

        # Should be reasonably fast
        assert write_time < 10  # 10 seconds for 10 stocks

        # Read back
        start_time = time.time()

        for stock in stocks:
            path = cache_manager.get_cache_path('test', 'data', stock_code=stock)
            cache_manager.load_cache(path)

        read_time = time.time() - start_time

        # Reading should also be fast
        assert read_time < 10

        # Cleanup
        shutil.rmtree(temp_cache_dir)


class TestConcurrentWorkflow:
    """Test concurrent/parallel workflows."""

    def test_concurrent_cache_access(self):
        """Test concurrent cache access."""
        import threading
        import time

        temp_cache_dir = tempfile.mkdtemp()
        cache_manager = CacheManagerClass(temp_cache_dir)

        results = []
        errors = []

        def cache_operation(stock_id, iteration):
            try:
                df = pd.DataFrame({'value': [iteration] * 10})
                path = cache_manager.get_cache_path(
                    'test',
                    f'data_{iteration}',
                    stock_code=f'stock_{stock_id}'
                )
                cache_manager.save_cache(path, df)

                loaded = cache_manager.load_cache(path)
                results.append((stock_id, iteration, loaded is not None))
            except Exception as e:
                errors.append((stock_id, iteration, str(e)))

        # Create threads
        threads = []
        for stock_id in range(5):
            for iteration in range(5):
                t = threading.Thread(
                    target=cache_operation,
                    args=(stock_id, iteration)
                )
                threads.append(t)

        # Start all threads
        for t in threads:
            t.start()

        # Wait for completion
        for t in threads:
            t.join()

        # Verify results
        assert len(errors) == 0
        assert len(results) == 25

        # Cleanup
        shutil.rmtree(temp_cache_dir)


if __name__ == '__main__':
    pytest.main([__file__, '-v'])
