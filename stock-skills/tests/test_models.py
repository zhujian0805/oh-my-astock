"""Comprehensive tests for data models."""
import pytest
import pandas as pd
import numpy as np
from datetime import datetime
import sys
import os

sys.path.insert(0, os.path.join(os.path.dirname(__file__), ".."))

from lib.models import StockData


class TestStockData:
    """Test StockData model initialization and operations."""
    
    def test_initialization_with_all_fields(self):
        """Test StockData initialization with all fields."""
        data = StockData(
            code="600000",
            date=pd.Timestamp("2024-01-01"),
            open_price=100.0,
            close_price=102.5,
            high=103.0,
            low=99.5,
            change_pct=2.5,
            change_amount=2.5,
            amplitude=3.5,
            volume=1000000,
            amount=102500000,
            turnover=0.5
        )
        
        assert data.code == "600000"
        assert data.close_price == 102.5
        assert data.change_pct == 2.5
        assert data.volume == 1000000
    
    def test_initialization_minimal(self):
        """Test initialization with minimal fields."""
        data = StockData(
            code="000001",
            date=pd.Timestamp("2024-01-02"),
            open_price=50.0,
            close_price=51.0,
            high=51.5,
            low=49.8,
            change_pct=2.0,
            change_amount=1.0,
            amplitude=3.4,
            volume=500000,
            amount=25500000,
            turnover=0.3
        )
        
        assert data.code == "000001"
        assert data.open_price == 50.0
    
    def test_negative_prices(self):
        """Test handling of negative prices."""
        data = StockData(
            code="600000",
            date=pd.Timestamp("2024-01-01"),
            open_price=-100.0,
            close_price=102.5,
            high=103.0,
            low=99.5,
            change_pct=-2.5,
            change_amount=-2.5,
            amplitude=-3.5,
            volume=1000000,
            amount=102500000,
            turnover=0.5
        )
        
        assert data.open_price == -100.0
        assert data.change_pct == -2.5
    
    def test_zero_volume(self):
        """Test handling of zero volume."""
        data = StockData(
            code="600000",
            date=pd.Timestamp("2024-01-01"),
            open_price=100.0,
            close_price=102.5,
            high=103.0,
            low=99.5,
            change_pct=2.5,
            change_amount=2.5,
            amplitude=3.5,
            volume=0,
            amount=0,
            turnover=0.0
        )
        
        assert data.volume == 0
        assert data.amount == 0
    
    def test_large_numbers(self):
        """Test handling of large numbers."""
        data = StockData(
            code="600000",
            date=pd.Timestamp("2024-01-01"),
            open_price=1000.123456,
            close_price=1002.5,
            high=1003.0,
            low=999.5,
            change_pct=0.25,
            change_amount=2.5,
            amplitude=3.5,
            volume=1000000000,
            amount=1002500000000,
            turnover=95.5
        )
        
        assert data.volume == 1000000000
        assert data.open_price == 1000.123456
