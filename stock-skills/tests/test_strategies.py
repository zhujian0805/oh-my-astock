"""Parametrized tests for all strategy implementations."""
import pytest
import pandas as pd
import numpy as np
import sys
import os
sys.path.insert(0, os.path.join(os.path.dirname(__file__), ".."))

from strategy.rsi_strategy import RSIStrategy
from strategy.macd_strategy import MACDStrategy
from strategy.moving_average_strategy import MovingAverageStrategy
from strategy.bollinger_bands_strategy import BollingerBandsStrategy
from strategy.base_strategy import StrategyResult


@pytest.fixture
def sample_data():
    """Create sample stock data for testing."""
    np.random.seed(42)
    dates = pd.date_range(start="2023-01-01", periods=100, freq="D")
    
    # Create realistic price data with trends
    base_price = 100
    prices = []
    for i in range(100):
        # Add some trend and noise
        trend = 0.001 * i  # slight upward trend
        noise = np.random.normal(0, 0.5)
        price = base_price * (1 + trend) + noise
        prices.append(max(price, 1))  # Ensure positive prices
        base_price = prices[-1]
    
    return pd.DataFrame({
        "date": dates,
        "open": prices,
        "high": [p + abs(np.random.normal(0, 0.2)) for p in prices],
        "low": [p - abs(np.random.normal(0, 0.2)) for p in prices],
        "close": prices,
        "volume": np.random.randint(10000, 100000, 100)
    })


class TestRSIStrategy:
    """Test RSI Strategy."""
    
    def test_rsi_initialization(self, sample_data):
        """Test RSI strategy initialization."""
        strategy = RSIStrategy(sample_data)
        assert strategy.period == 14
        assert strategy.overbought == 70
        assert strategy.oversold == 30
    
    def test_rsi_custom_parameters(self, sample_data):
        """Test RSI with custom parameters."""
        strategy = RSIStrategy(sample_data, period=21, overbought=75, oversold=25)
        assert strategy.period == 21
        assert strategy.overbought == 75
        assert strategy.oversold == 25
    
    def test_rsi_analysis(self, sample_data):
        """Test RSI analysis returns valid result."""
        strategy = RSIStrategy(sample_data)
        result = strategy.analyze()
        
        assert isinstance(result, StrategyResult)
        assert result.signal in ["Buy", "Sell", "Hold"]
        assert isinstance(result.confidence, (int, float))
        assert 0.0 <= result.confidence <= 1.0
    
    def test_rsi_insufficient_data(self):
        """Test RSI with insufficient data."""
        small_data = pd.DataFrame({
            "close": [100, 101, 102],
            "high": [102, 103, 104],
            "low": [98, 99, 100],
            "volume": [1000, 1100, 1200]
        })
        
        strategy = RSIStrategy(small_data)
        result = strategy.apply_strategy()
        
        assert result.signal == "Hold"
        assert "Insufficient data" in result.description


class TestMACDStrategy:
    """Test MACD Strategy."""
    
    def test_macd_initialization(self, sample_data):
        """Test MACD strategy initialization."""
        strategy = MACDStrategy(sample_data)
        assert strategy.fast_period == 12
        assert strategy.slow_period == 26
        assert strategy.signal_period == 9
    
    def test_macd_custom_parameters(self, sample_data):
        """Test MACD with custom parameters."""
        strategy = MACDStrategy(sample_data, fast_period=8, slow_period=21, signal_period=5)
        assert strategy.fast_period == 8
        assert strategy.slow_period == 21
        assert strategy.signal_period == 5
    
    def test_macd_analysis(self, sample_data):
        """Test MACD analysis returns valid result."""
        strategy = MACDStrategy(sample_data)
        result = strategy.analyze()
        
        assert isinstance(result, StrategyResult)
        assert result.signal in ["Buy", "Sell", "Hold"]
        assert isinstance(result.confidence, (int, float))
        assert 0.0 <= result.confidence <= 1.0
        
        # Check metadata contains MACD info
        assert "macd" in result.metadata
        assert "signal" in result.metadata
        assert "histogram" in result.metadata
    
    def test_macd_insufficient_data(self):
        """Test MACD with insufficient data."""
        small_data = pd.DataFrame({
            "close": [100, 101, 102],
            "high": [102, 103, 104],
            "low": [98, 99, 100],
            "volume": [1000, 1100, 1200]
        })
        
        strategy = MACDStrategy(small_data)
        result = strategy.apply_strategy()
        
        assert result.signal == "Hold"
        assert "Insufficient data" in result.description


class TestMovingAverageStrategy:
    """Test Moving Average Strategy."""
    
    def test_ma_initialization(self, sample_data):
        """Test MA strategy initialization."""
        strategy = MovingAverageStrategy(sample_data)
        assert strategy.short_window == 10
        assert strategy.long_window == 50
    
    def test_ma_custom_parameters(self, sample_data):
        """Test MA with custom parameters."""
        strategy = MovingAverageStrategy(sample_data, short_window=5, long_window=20)
        assert strategy.short_window == 5
        assert strategy.long_window == 20
    
    def test_ma_analysis(self, sample_data):
        """Test MA analysis returns valid result."""
        strategy = MovingAverageStrategy(sample_data)
        result = strategy.analyze()
        
        assert isinstance(result, StrategyResult)
        assert result.signal in ["Buy", "Sell", "Hold"]
        assert isinstance(result.confidence, (int, float))
        assert 0.0 <= result.confidence <= 1.0
    
    def test_ma_insufficient_data(self):
        """Test MA with insufficient data."""
        small_data = pd.DataFrame({
            "close": [100, 101, 102],
            "high": [102, 103, 104],
            "low": [98, 99, 100],
            "volume": [1000, 1100, 1200]
        })
        
        strategy = MovingAverageStrategy(small_data)
        result = strategy.apply_strategy()
        
        assert result.signal == "Hold"
        assert "Insufficient data" in result.description


class TestBollingerBandsStrategy:
    """Test Bollinger Bands Strategy."""
    
    def test_bb_initialization(self, sample_data):
        """Test BB strategy initialization."""
        strategy = BollingerBandsStrategy(sample_data)
        assert strategy.timeperiod == 20
        assert strategy.num_std == 2
    
    def test_bb_custom_parameters(self, sample_data):
        """Test BB with custom parameters."""
        strategy = BollingerBandsStrategy(sample_data, timeperiod=10, num_std=1.5)
        assert strategy.timeperiod == 10
        assert strategy.num_std == 1.5
    
    def test_bb_analysis(self, sample_data):
        """Test BB analysis returns valid result."""
        strategy = BollingerBandsStrategy(sample_data)
        result = strategy.analyze()
        
        assert isinstance(result, StrategyResult)
        assert result.signal in ["Buy", "Sell", "Hold"]
        assert isinstance(result.confidence, (int, float))
        assert 0.0 <= result.confidence <= 1.0
    
    def test_bb_insufficient_data(self):
        """Test BB with insufficient data."""
        small_data = pd.DataFrame({
            "close": [100, 101, 102],
            "high": [102, 103, 104],
            "low": [98, 99, 100],
            "volume": [1000, 1100, 1200]
        })
        
        strategy = BollingerBandsStrategy(small_data)
        result = strategy.apply_strategy()
        
        assert result.signal == "Hold"
        assert "Insufficient data" in result.description
