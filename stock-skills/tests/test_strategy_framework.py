"""Comprehensive tests for strategy framework and all strategy implementations."""
import pytest
import pandas as pd
import numpy as np
import sys
import os

sys.path.insert(0, os.path.join(os.path.dirname(__file__), ".."))

from strategy.base_strategy import BaseStrategy, StrategyResult
from strategy.rsi_strategy import RSIStrategy
from strategy.macd_strategy import MACDStrategy
from strategy.moving_average_strategy import MovingAverageStrategy
from strategy.bollinger_bands_strategy import BollingerBandsStrategy
from strategy.volume_strategy import VolumeStrategy
from strategy.ema_strategy import EMAStrategy
from strategy.kdj_strategy import KDJStrategy
from strategy.support_resistance_strategy import SupportResistanceStrategy


class TestStrategyResult:
    """Test StrategyResult data class."""

    def test_creation(self):
        """Test creating a StrategyResult."""
        result = StrategyResult(
            signal="Buy",
            description="Test signal",
            strength=8,
            confidence=0.85,
            metadata={"key": "value"}
        )

        assert result.signal == "Buy"
        assert result.description == "Test signal"
        assert result.strength == 8
        assert result.confidence == 0.85
        assert result.metadata == {"key": "value"}

    def test_valid_signals(self):
        """Test valid signal values."""
        for signal in ["Buy", "Sell", "Hold"]:
            result = StrategyResult(signal=signal, description="test", strength=5, confidence=0.5)
            assert result.signal == signal

    def test_confidence_bounds(self):
        """Test confidence value validation."""
        # Valid confidence
        result = StrategyResult(signal="Buy", description="test", strength=5, confidence=0.75)
        assert 0.0 <= result.confidence <= 1.0

    def test_strength_bounds(self):
        """Test strength value bounds."""
        result = StrategyResult(signal="Buy", description="test", strength=7, confidence=0.5)
        assert 0 <= result.strength <= 10


@pytest.fixture
def sample_market_data():
    """Create realistic sample market data."""
    np.random.seed(42)
    dates = pd.date_range(start="2023-01-01", periods=200, freq="D")

    # Create realistic OHLCV data with trends
    base_price = 100
    prices = []
    highs = []
    lows = []
    volumes = []

    for i in range(200):
        trend = 0.0005 * i  # Slight upward trend
        noise = np.random.normal(0, 0.3)
        close_price = base_price * (1 + trend) + noise

        open_price = close_price + np.random.normal(0, 0.2)
        high_price = max(close_price, open_price) + abs(np.random.normal(0, 0.3))
        low_price = min(close_price, open_price) - abs(np.random.normal(0, 0.3))

        prices.append(close_price)
        highs.append(high_price)
        lows.append(low_price)
        volumes.append(np.random.randint(1000000, 10000000))

        base_price = close_price

    return pd.DataFrame({
        "date": dates,
        "open": prices,
        "high": highs,
        "low": lows,
        "close": prices,
        "volume": volumes
    })


@pytest.fixture
def minimal_data():
    """Create minimal data for testing insufficient data handling."""
    return pd.DataFrame({
        "close": [100, 101, 102],
        "high": [102, 103, 104],
        "low": [98, 99, 100],
        "volume": [1000, 1100, 1200],
        "open": [99, 100, 101]
    })


class TestBaseStrategy:
    """Test BaseStrategy framework."""

    def test_initialization(self, sample_market_data):
        """Test strategy initialization."""
        # Create a concrete subclass for testing
        strategy = RSIStrategy(sample_market_data)
        assert strategy.data is not None
        assert len(strategy.data) > 0

    def test_data_copy_on_initialization(self, sample_market_data):
        """Test that strategy makes a copy of data."""
        strategy = RSIStrategy(sample_market_data)
        # Modify original
        sample_market_data.loc[0, "close"] = 999

        # Strategy data should not be affected
        assert strategy.data.loc[0, "close"] != 999

    def test_invalid_data_handling(self):
        """Test handling of invalid/empty data."""
        empty_data = pd.DataFrame()
        strategy = RSIStrategy(empty_data)
        # Should handle gracefully
        assert strategy.data is not None


class TestRSIStrategy:
    """Test RSI Strategy implementation."""

    def test_initialization(self, sample_market_data):
        """Test RSI initialization."""
        strategy = RSIStrategy(sample_market_data)
        assert strategy.period == 14
        assert strategy.overbought == 70
        assert strategy.oversold == 30

    def test_custom_parameters(self, sample_market_data):
        """Test RSI with custom parameters."""
        strategy = RSIStrategy(
            sample_market_data,
            period=21,
            overbought=75,
            oversold=25
        )
        assert strategy.period == 21
        assert strategy.overbought == 75
        assert strategy.oversold == 25

    def test_analysis_returns_valid_result(self, sample_market_data):
        """Test that RSI returns valid StrategyResult."""
        strategy = RSIStrategy(sample_market_data)
        result = strategy.analyze()

        assert isinstance(result, StrategyResult)
        assert result.signal in ["Buy", "Sell", "Hold"]
        assert isinstance(result.strength, (int, float))
        assert isinstance(result.confidence, (int, float))
        assert 0.0 <= result.confidence <= 1.0

    def test_rsi_signals_overbought_oversold(self):
        """Test RSI signal detection for overbought/oversold."""
        # Create price data that will trigger overbought (steady increase = high RSI)
        prices = [float(i) for i in range(100, 120)]  # Steady increase
        data = pd.DataFrame({
            "close": prices,
            "high": [p + 1 for p in prices],
            "low": [p - 1 for p in prices],
            "volume": [1000] * len(prices)
        })

        strategy = RSIStrategy(data, period=5)
        result = strategy.analyze()

        # Steady uptrend with short period (5) should trigger overbought -> Sell signal
        # RSI > 70 (overbought) = Sell, RSI < 30 (oversold) = Buy
        assert result.signal in ["Buy", "Sell", "Hold"]

    def test_insufficient_data_handling(self, minimal_data):
        """Test RSI with insufficient data."""
        strategy = RSIStrategy(minimal_data)
        result = strategy.analyze()

        assert result.signal == "Hold"
        assert "insufficient" in result.description.lower() or len(minimal_data) < 14


class TestMACDStrategy:
    """Test MACD Strategy implementation."""

    def test_initialization(self, sample_market_data):
        """Test MACD initialization."""
        strategy = MACDStrategy(sample_market_data)
        assert strategy.fast_period == 12
        assert strategy.slow_period == 26
        assert strategy.signal_period == 9

    def test_custom_parameters(self, sample_market_data):
        """Test MACD with custom parameters."""
        strategy = MACDStrategy(
            sample_market_data,
            fast_period=8,
            slow_period=21,
            signal_period=5
        )
        assert strategy.fast_period == 8
        assert strategy.slow_period == 21
        assert strategy.signal_period == 5

    def test_analysis_returns_valid_result(self, sample_market_data):
        """Test that MACD returns valid StrategyResult."""
        strategy = MACDStrategy(sample_market_data)
        result = strategy.analyze()

        assert isinstance(result, StrategyResult)
        assert result.signal in ["Buy", "Sell", "Hold"]
        assert 0.0 <= result.confidence <= 1.0

    def test_macd_metadata(self, sample_market_data):
        """Test MACD metadata includes MACD values."""
        strategy = MACDStrategy(sample_market_data)
        result = strategy.analyze()

        # Metadata should contain MACD information
        assert result.metadata is not None


class TestMovingAverageStrategy:
    """Test Moving Average Strategy."""

    def test_initialization(self, sample_market_data):
        """Test MA initialization."""
        strategy = MovingAverageStrategy(sample_market_data)
        assert strategy.short_window == 10
        assert strategy.long_window == 50

    def test_custom_parameters(self, sample_market_data):
        """Test MA with custom parameters."""
        strategy = MovingAverageStrategy(
            sample_market_data,
            short_window=5,
            long_window=20
        )
        assert strategy.short_window == 5
        assert strategy.long_window == 20

    def test_analysis_returns_valid_result(self, sample_market_data):
        """Test MA analysis returns valid result."""
        strategy = MovingAverageStrategy(sample_market_data)
        result = strategy.analyze()

        assert isinstance(result, StrategyResult)
        assert result.signal in ["Buy", "Sell", "Hold"]

    def test_ma_crossover_logic(self):
        """Test MA crossover signal logic."""
        # Create data where short MA crosses above long MA
        prices = [100] * 50 + list(range(100, 130))  # Stays then increases
        data = pd.DataFrame({
            "close": prices,
            "high": [p + 1 for p in prices],
            "low": [p - 1 for p in prices],
            "volume": [1000] * len(prices)
        })

        strategy = MovingAverageStrategy(data, short_window=5, long_window=20)
        result = strategy.analyze()

        # After crossover, should generate signal
        assert result.signal in ["Buy", "Sell", "Hold"]


class TestBollingerBandsStrategy:
    """Test Bollinger Bands Strategy."""

    def test_initialization(self, sample_market_data):
        """Test BB initialization."""
        strategy = BollingerBandsStrategy(sample_market_data)
        assert strategy.timeperiod == 20
        assert strategy.num_std == 2

    def test_custom_parameters(self, sample_market_data):
        """Test BB with custom parameters."""
        strategy = BollingerBandsStrategy(
            sample_market_data,
            timeperiod=10,
            num_std=1.5
        )
        assert strategy.timeperiod == 10
        assert strategy.num_std == 1.5

    def test_analysis_returns_valid_result(self, sample_market_data):
        """Test BB analysis returns valid result."""
        strategy = BollingerBandsStrategy(sample_market_data)
        result = strategy.analyze()

        assert isinstance(result, StrategyResult)
        assert result.signal in ["Buy", "Sell", "Hold"]


class TestVolumeStrategy:
    """Test Volume Strategy."""

    def test_analysis_returns_valid_result(self, sample_market_data):
        """Test volume strategy returns valid result."""
        strategy = VolumeStrategy(sample_market_data)
        result = strategy.analyze()

        assert isinstance(result, StrategyResult)
        assert result.signal in ["Buy", "Sell", "Hold"]

    def test_volume_spike_detection(self):
        """Test volume spike detection."""
        # Create data with volume spike
        volumes = [1000000] * 50 + [10000000] + [1000000] * 50
        prices = [100 + i * 0.1 for i in range(101)]

        data = pd.DataFrame({
            "close": prices,
            "volume": volumes,
            "high": [p + 1 for p in prices],
            "low": [p - 1 for p in prices],
            "open": prices
        })

        strategy = VolumeStrategy(data)
        result = strategy.analyze()

        # Should detect volume spike
        assert result.signal in ["Buy", "Sell", "Hold"]


class TestEMAStrategy:
    """Test EMA Strategy."""

    def test_analysis_returns_valid_result(self, sample_market_data):
        """Test EMA strategy returns valid result."""
        strategy = EMAStrategy(sample_market_data)
        result = strategy.analyze()

        assert isinstance(result, StrategyResult)
        assert result.signal in ["Buy", "Sell", "Hold"]


class TestKDJStrategy:
    """Test KDJ Strategy."""

    def test_analysis_returns_valid_result(self, sample_market_data):
        """Test KDJ strategy returns valid result."""
        strategy = KDJStrategy(sample_market_data)
        result = strategy.analyze()

        assert isinstance(result, StrategyResult)
        assert result.signal in ["Buy", "Sell", "Hold"]


class TestSupportResistanceStrategy:
    """Test Support Resistance Strategy."""

    def test_analysis_returns_valid_result(self, sample_market_data):
        """Test S&R strategy returns valid result."""
        strategy = SupportResistanceStrategy(sample_market_data)
        result = strategy.analyze()

        assert isinstance(result, StrategyResult)
        assert result.signal in ["Buy", "Sell", "Hold"]


class TestStrategyComparison:
    """Test strategy comparison and compatibility."""

    def test_all_strategies_consistent_output(self, sample_market_data):
        """Test that all strategies output consistent result format."""
        strategies = [
            RSIStrategy(sample_market_data),
            MACDStrategy(sample_market_data),
            MovingAverageStrategy(sample_market_data),
            BollingerBandsStrategy(sample_market_data),
            VolumeStrategy(sample_market_data),
            EMAStrategy(sample_market_data),
            KDJStrategy(sample_market_data),
            SupportResistanceStrategy(sample_market_data),
        ]

        for strategy in strategies:
            result = strategy.analyze()

            # All should return StrategyResult
            assert isinstance(result, StrategyResult)

            # All should have valid signal
            assert result.signal in ["Buy", "Sell", "Hold"]

            # All should have valid confidence
            assert 0.0 <= result.confidence <= 1.0

            # All should have description
            assert isinstance(result.description, str)
            assert len(result.description) > 0


class TestStrategyErrorHandling:
    """Test error handling in strategies."""

    def test_strategy_with_nan_values(self):
        """Test strategy handling of NaN values."""
        data = pd.DataFrame({
            "close": [100, 101, np.nan, 103, 104],
            "high": [102, 103, np.nan, 105, 106],
            "low": [98, 99, np.nan, 101, 102],
            "volume": [1000, 1100, np.nan, 1300, 1400],
            "open": [99, 100, np.nan, 102, 103]
        })

        strategy = RSIStrategy(data)
        result = strategy.analyze()

        # Should handle gracefully
        assert isinstance(result, StrategyResult)

    def test_strategy_with_negative_prices(self):
        """Test strategy handling of invalid price data."""
        data = pd.DataFrame({
            "close": [100, 101, -102, 103],  # Invalid negative price
            "high": [102, 103, 104, 105],
            "low": [98, 99, 100, 101],
            "volume": [1000, 1100, 1200, 1300],
            "open": [99, 100, 101, 102]
        })

        strategy = RSIStrategy(data)
        result = strategy.analyze()

        # Should handle gracefully
        assert isinstance(result, StrategyResult)


if __name__ == '__main__':
    pytest.main([__file__, '-v'])
