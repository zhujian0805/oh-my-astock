"""Comprehensive edge case and boundary condition tests."""
import pytest
import pandas as pd
import numpy as np
import sys
import os
from datetime import datetime, timedelta

sys.path.insert(0, os.path.join(os.path.dirname(__file__), ".."))

from lib.data_utils import normalize_column_names, validate_required_columns
from strategy.base_strategy import StrategyResult, BaseStrategy


class TestBoundaryConditions:
    """Test boundary conditions and edge cases."""
    
    def test_single_row_dataframe(self):
        """Test with single-row DataFrame."""
        df = pd.DataFrame({
            'close': [100.0],
            'high': [101.0],
            'low': [99.0],
            'volume': [1000]
        })
        
        result = validate_required_columns(df)
        assert result is True
    
    def test_all_nan_column(self):
        """Test DataFrame with all NaN values in one column."""
        df = pd.DataFrame({
            'close': [np.nan, np.nan, np.nan],
            'high': [101.0, 102.0, 103.0],
            'low': [99.0, 100.0, 101.0],
            'volume': [1000, 1100, 1200]
        })
        
        result = validate_required_columns(df)
        assert result is True
    
    def test_zero_valued_prices(self):
        """Test with zero prices (unusual but valid)."""
        df = pd.DataFrame({
            'close': [0.0, 0.0, 0.0],
            'high': [0.1, 0.1, 0.1],
            'low': [0.0, 0.0, 0.0],
            'volume': [0, 0, 0]
        })
        
        result = validate_required_columns(df)
        assert result is True
    
    def test_extreme_price_values(self):
        """Test with extreme price values."""
        df = pd.DataFrame({
            'close': [1e-10, 1e10, 1e20],
            'high': [1e-10, 1e10, 1e20],
            'low': [1e-10, 1e10, 1e20],
            'volume': [1, 1000000, int(1e15)]
        })
        
        result = validate_required_columns(df)
        assert result is True
    
    def test_mixed_dtypes_same_column(self):
        """Test DataFrame with mixed data types in same column."""
        df = pd.DataFrame({
            'close': [100.0, '101.5', 102],
            'high': [101.0, 102.0, 103.0],
            'low': [99.0, 100.0, 101.0],
            'volume': [1000, 1100, 1200]
        })
        
        # Should still validate (dtype coercion happens elsewhere)
        result = validate_required_columns(df)
        assert result is True
    
    def test_duplicate_rows(self):
        """Test DataFrame with duplicate rows."""
        df = pd.DataFrame({
            'close': [100.0, 100.0, 100.0],
            'high': [101.0, 101.0, 101.0],
            'low': [99.0, 99.0, 99.0],
            'volume': [1000, 1000, 1000]
        })
        
        result = validate_required_columns(df)
        assert result is True
    
    def test_unsorted_dates(self):
        """Test DataFrame with unsorted dates."""
        df = pd.DataFrame({
            'date': ['2024-01-03', '2024-01-01', '2024-01-02'],
            'close': [100.0, 101.0, 102.0],
            'high': [101.0, 102.0, 103.0],
            'low': [99.0, 100.0, 101.0],
            'volume': [1000, 1100, 1200]
        })
        
        result = validate_required_columns(df)
        assert result is True
    
    def test_negative_volumes(self):
        """Test with negative volume (data error)."""
        df = pd.DataFrame({
            'close': [100.0, 101.0, 102.0],
            'high': [101.0, 102.0, 103.0],
            'low': [99.0, 100.0, 101.0],
            'volume': [-1000, -1100, -1200]
        })
        
        # Should still validate (data quality check is separate)
        result = validate_required_columns(df)
        assert result is True
    
    def test_high_lower_than_low(self):
        """Test where high is lower than low (data error)."""
        df = pd.DataFrame({
            'close': [100.0, 101.0, 102.0],
            'high': [99.0, 100.0, 101.0],   # High is lower than low
            'low': [100.0, 102.0, 103.0],   # Low is higher than high
            'volume': [1000, 1100, 1200]
        })
        
        result = validate_required_columns(df)
        assert result is True
    
    def test_close_outside_high_low(self):
        """Test where close is outside high-low range."""
        df = pd.DataFrame({
            'close': [110.0, 101.0, 102.0],  # First close > high
            'high': [101.0, 102.0, 103.0],
            'low': [99.0, 100.0, 101.0],
            'volume': [1000, 1100, 1200]
        })
        
        result = validate_required_columns(df)
        assert result is True


class TestStrategyResultEdgeCases:
    """Test StrategyResult edge cases."""
    
    def test_result_with_empty_metadata(self):
        """Test StrategyResult with empty metadata."""
        result = StrategyResult("Buy", metadata={})
        assert result.metadata == {}
    
    def test_result_with_none_metadata(self):
        """Test StrategyResult with None metadata."""
        result = StrategyResult("Buy", metadata=None)
        assert result.metadata == {}
    
    def test_result_signal_variations(self):
        """Test various signal values."""
        signals = ["Buy", "Sell", "Hold", "Strong Buy", "Strong Sell", ""]
        for signal in signals:
            result = StrategyResult(signal)
            assert result.signal == signal
    
    def test_result_extreme_strength_values(self):
        """Test extreme strength values."""
        values = [-1.0, -0.5, 0.0, 0.5, 1.0, -2.0, 2.0]
        for strength in values:
            result = StrategyResult("Buy", strength=strength)
            assert result.strength == strength
    
    def test_result_extreme_confidence_values(self):
        """Test extreme confidence values."""
        values = [0.0, 0.5, 1.0, -0.1, 1.5]  # Including invalid ranges
        for confidence in values:
            result = StrategyResult("Buy", confidence=confidence)
            assert result.confidence == confidence
    
    def test_result_to_dict_conversion(self):
        """Test StrategyResult to dictionary conversion."""
        result = StrategyResult(
            signal="Buy",
            description="Test signal",
            strength=0.8,
            confidence=0.9,
            metadata={"indicator": "MACD"}
        )
        
        d = result.to_dict()
        assert d["signal"] == "Buy"
        assert d["description"] == "Test signal"
        assert d["strength"] == 0.8
        assert d["confidence"] == 0.9
        assert d["metadata"]["indicator"] == "MACD"
    
    def test_result_string_representation(self):
        """Test StrategyResult string representation."""
        result = StrategyResult("Buy", "Strong uptrend")
        assert "Buy" in str(result)
        assert "Strong uptrend" in str(result)
    
    def test_result_without_description(self):
        """Test StrategyResult without description."""
        result = StrategyResult("Buy")
        assert result.description == ""
        assert str(result) == "Buy"
