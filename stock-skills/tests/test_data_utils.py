"""Unit tests for lib/data_utils.py"""
import pytest
import pandas as pd
import numpy as np
from datetime import datetime
import sys
import os
sys.path.insert(0, os.path.join(os.path.dirname(__file__), ".."))
from lib.data_utils import normalize_column_names, validate_required_columns, normalize_data_types

class TestNormalizeColumnNames:
    """Test column name normalization."""
    
    def test_normalize_chinese_columns(self):
        """Test normalization of Chinese column names."""
        data = pd.DataFrame({
            "收盘": [100, 101, 102],
            "开盘": [99, 100, 101],
            "最高": [102, 103, 104],
            "最低": [98, 99, 100],
            "成交量": [1000, 1100, 1200],
            "涨跌幅": [0.01, 0.02, 0.03]
        })
        
        normalized = normalize_column_names(data)
        
        assert "close" in normalized.columns
        assert "open" in normalized.columns
        assert "high" in normalized.columns
        assert "low" in normalized.columns
        assert "volume" in normalized.columns
        assert "pct_change" in normalized.columns
        
        # Check that original columns still exist
        assert "收盘" in normalized.columns
        assert "成交量" in normalized.columns
    
    def test_no_normalization_needed(self):
        """Test when no normalization is needed."""
        data = pd.DataFrame({
            "close": [100, 101, 102],
            "open": [99, 100, 101],
            "volume": [1000, 1100, 1200]
        })
        
        normalized = normalize_column_names(data)
        
        assert "close" in normalized.columns
        assert "open" in normalized.columns
        assert "volume" in normalized.columns
    
    def test_vol_column_handling(self):
        """Test handling of alternative volume column names."""
        data = pd.DataFrame({
            "vol": [1000, 1100, 1200],
            "close": [100, 101, 102]
        })
        
        normalized = normalize_column_names(data)
        
        assert "volume" in normalized.columns
        assert normalized["volume"].equals(data["vol"])

class TestValidateRequiredColumns:
    """Test required columns validation."""
    
    def test_all_columns_present(self):
        """Test when all required columns are present."""
        data = pd.DataFrame({
            "close": [100, 101],
            "high": [102, 103],
            "low": [98, 99],
            "volume": [1000, 1100]
        })
        
        assert validate_required_columns(data)
        assert validate_required_columns(data, ["close", "volume"])
    
    def test_missing_columns(self):
        """Test when required columns are missing."""
        data = pd.DataFrame({
            "close": [100, 101],
            "high": [102, 103]
        })
        
        assert not validate_required_columns(data)
        assert not validate_required_columns(data, ["close", "volume"])
    
    def test_custom_required_columns(self):
        """Test with custom required columns."""
        data = pd.DataFrame({
            "close": [100, 101],
            "custom_col": [1, 2]
        })
        
        assert validate_required_columns(data, ["close", "custom_col"])
        assert not validate_required_columns(data, ["close", "missing_col"])

class TestNormalizeDataTypes:
    """Test data type normalization."""
    
    def test_date_column_normalization(self):
        """Test date column normalization."""
        data = pd.DataFrame({
            "date": ["2023-01-01", "2023-01-02"],
            "close": [100, 101]
        })
        
        normalized = normalize_data_types(data)
        
        # Date column becomes the index
        assert isinstance(normalized.index, pd.DatetimeIndex)
        assert "date" not in normalized.columns
    
    def test_numeric_column_normalization(self):
        """Test numeric column normalization."""
        data = pd.DataFrame({
            "close": ["100", "101.5"],
            "volume": ["1000", "1100"],
            "change": [0.01, "0.02"]
        })
        
        normalized = normalize_data_types(data)
        
        assert pd.api.types.is_numeric_dtype(normalized["close"])
        assert pd.api.types.is_numeric_dtype(normalized["volume"])
        assert pd.api.types.is_numeric_dtype(normalized["change"])
    
    def test_index_setting(self):
        """Test that date column is set as index when present."""
        data = pd.DataFrame({
            "date": pd.to_datetime(["2023-01-01", "2023-01-02"]),
            "close": [100, 101]
        })
        
        normalized = normalize_data_types(data)
        
        assert isinstance(normalized.index, pd.DatetimeIndex)
    
    def test_invalid_date_handling(self):
        """Test handling of invalid dates."""
        data = pd.DataFrame({
            "date": ["2023-01-01", "invalid-date", "2023-01-03"],
            "close": [100, 101, 102]
        })
        
        normalized = normalize_data_types(data)
        
        # Should have NaT for invalid date in index
        assert pd.isna(normalized.index[1])
        assert normalized.index[0] == pd.Timestamp("2023-01-01")
        assert normalized.index[2] == pd.Timestamp("2023-01-03")
    
    def test_invalid_numeric_handling(self):
        """Test handling of invalid numeric values."""
        data = pd.DataFrame({
            "close": [100, "invalid", 102],
            "volume": [1000, 1100, 1200]
        })
        
        normalized = normalize_data_types(data)
        
        # Should have NaN for invalid numeric
        assert pd.isna(normalized["close"].iloc[1])
        assert normalized["close"].iloc[0] == 100.0
        assert normalized["close"].iloc[2] == 102.0
