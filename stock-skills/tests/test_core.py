"""Integration tests for core components."""
import pytest
import pandas as pd
import numpy as np
from unittest.mock import patch, MagicMock, Mock
import sys
import os
sys.path.insert(0, os.path.join(os.path.dirname(__file__), ".."))

from core.config_manager import ConfigManager
from core.strategy_loader import StrategyLoader
from core.result_writer import ResultWriter
from core.evaluator import StockEvaluator
from core.strategy_applier import StrategyApplier
from strategy.rsi_strategy import RSIStrategy


def test_rsi_evaluation_without_talib():
    data = pd.DataFrame({'close': [100 + i * 0.1 + (i % 3) for i in range(100)]})
    with patch.dict(sys.modules, {'talib': None}):
        results = StrategyApplier().apply_strategies(data, [('RSIStrategy', RSIStrategy)], '600403')
    assert 'RSI:' in results['RSIStrategy']
    assert 'Skipped' not in results['RSIStrategy']
    assert 'Fallback' not in results['RSIStrategy']


class TestConfigManager:
    """Test ConfigManager functionality."""

    def test_load_config_default(self):
        """Test loading config with defaults."""
        manager = ConfigManager()

        # ConfigManager loads on init
        assert manager.config is not None
        assert "strategies" in manager.config
        assert "data" in manager.config
        assert "cache" in manager.config

    def test_get_strategy_config(self):
        """Test getting strategies configuration."""
        manager = ConfigManager()
        config = manager.get_strategy_config()

        assert "include" in config
        assert "exclude" in config

    def test_get_cache_config(self):
        """Test getting cache configuration."""
        manager = ConfigManager()
        config = manager.get_cache_config()

        assert "enabled" in config
        assert "directory" in config
        assert "expiration_time" in config

    def test_determine_workers(self):
        """Test worker determination."""
        manager = ConfigManager()

        # Test default behavior
        workers = manager.determine_workers(None)
        assert isinstance(workers, int)
        assert workers > 0

        # Test explicit value
        workers = manager.determine_workers(5)
        assert workers == 5

    def test_filter_stocks(self):
        """Test stock filtering."""
        manager = ConfigManager()
        stocks = ['600000', '600001', '000001', '000002']

        # Test single pattern
        result = manager.filter_stocks(stocks, '600')
        assert '600000' in result
        assert '600001' in result
        assert '000001' not in result

    def test_get_date_ranges(self):
        """Test getting date ranges."""
        manager = ConfigManager()
        ranges = manager.get_date_ranges()

        assert len(ranges) == 3
        for date_range in ranges:
            assert 'start' in date_range
            assert 'end' in date_range
            assert 'desc' in date_range


class TestStrategyLoader:
    """Test StrategyLoader functionality."""

    def test_strategy_loader_initialization(self):
        """Test StrategyLoader initialization."""
        loader = StrategyLoader()
        assert loader is not None

    def test_get_all_strategies(self):
        """Test getting all strategies."""
        loader = StrategyLoader()
        strategies = loader.get_all_strategies()

        # Should return a list of tuples (name, class)
        assert isinstance(strategies, list)
        assert len(strategies) > 0

        # Each item should be a tuple with a name and a class
        for name, strategy_class in strategies:
            assert isinstance(name, str)
            assert hasattr(strategy_class, 'analyze')

    def test_list_strategies(self):
        """Test listing strategies."""
        loader = StrategyLoader()

        # list_strategies prints to console, just make sure it doesn't crash
        loader.list_strategies()

    def test_filter_strategies(self):
        """Test filtering strategies."""
        loader = StrategyLoader()
        all_strategies = loader.get_all_strategies()

        # Filter to just RSI
        if all_strategies:
            selected_names = [all_strategies[0][0]]
            filtered = loader.filter_strategies(all_strategies, selected_names)

            assert len(filtered) == 1
            assert filtered[0][0] == selected_names[0]


class TestResultWriter:
    """Test ResultWriter functionality."""

    def test_result_writer_initialization(self):
        """Test ResultWriter initialization."""
        writer = ResultWriter()
        assert writer is not None
        assert hasattr(writer, 'base_path')

    def test_result_writer_with_custom_base_path(self):
        """Test ResultWriter with custom base path."""
        custom_path = "/tmp/test_results"
        writer = ResultWriter(base_path=custom_path)
        # ResultWriter appends /evaluation_results to the base path
        assert custom_path in writer.base_path or writer.base_path.startswith(custom_path)

    @patch("builtins.open", create=True)
    def test_create_result_file(self, mock_open):
        """Test creating a result file."""
        mock_file = MagicMock()
        mock_open.return_value.__enter__.return_value = mock_file

        writer = ResultWriter()
        filepath = writer.create_result_file(
            "test_results.csv",
            ["RSI", "MACD", "MA"]
        )

        assert filepath is not None
        assert "test_results.csv" in filepath


class TestStockEvaluator:
    """Test StockEvaluator integration."""

    @pytest.mark.parametrize('pattern, expected', [
        ('600403', ['600403']),
        (' 600403,000001,600403 ', ['600403', '000001']),
        ('600403 | 000001', ['600403', '000001']),
        ('600', ['600403']),
        ('600403,000', ['600403', '000001']),
    ])
    def test_requested_codes_do_not_depend_on_market_listing(self, pattern, expected):
        evaluator = StockEvaluator()
        evaluator.data_provider = MagicMock()
        evaluator.data_provider.get_all_stock_codes.return_value = ['600403', '000001']
        evaluator.data_provider.stock_fetcher.get_stock_info.return_value = {'股票简称': '大有能源'}
        evaluator.strategy_loader = MagicMock()
        evaluator.strategy_loader.get_all_strategies.return_value = [('TestStrategy', Mock())]
        evaluator.result_writer = MagicMock()
        evaluator.process_chunk = Mock(return_value={})
        evaluator.load_stock_names = Mock()

        with patch('sys.argv', ['evaluate.py', '-s', pattern]):
            evaluator.run()

        assert evaluator.process_chunk.call_args.args[0] == expected
        if pattern in ('600', '600403,000'):
            evaluator.data_provider.get_all_stock_codes.assert_called_once()
            evaluator.load_stock_names.assert_called_once_with(expected)
        else:
            evaluator.data_provider.get_all_stock_codes.assert_not_called()
            evaluator.load_stock_names.assert_not_called()
            assert evaluator.stock_names['600403'] == '大有能源'

    def test_evaluator_initialization(self):
        """Test evaluator initialization."""
        evaluator = StockEvaluator()

        assert evaluator is not None
        assert hasattr(evaluator, 'config_manager')
        assert hasattr(evaluator, 'strategy_loader')

    def test_load_stock_names(self):
        """Test loading stock names method exists."""
        evaluator = StockEvaluator()

        # Just verify the method exists and is callable
        assert hasattr(evaluator, 'load_stock_names')
        assert callable(evaluator.load_stock_names)

    def test_evaluator_has_required_methods(self):
        """Test that evaluator has required methods."""
        evaluator = StockEvaluator()

        assert hasattr(evaluator, 'evaluate_stock')
        assert hasattr(evaluator, 'evaluate_stocks_parallel')
        assert hasattr(evaluator, 'run')
        assert callable(evaluator.evaluate_stock)
        assert callable(evaluator.evaluate_stocks_parallel)
        assert callable(evaluator.run)
