#!/usr/bin/env python3
"""
Test script to verify refactored strategies work correctly.
This is a standalone script, not a pytest test file.
Run with: python tests/test_refactored_strategies.py
"""

import sys
import os
import pandas as pd
import numpy as np
from datetime import datetime, timedelta

# Add parent directory to Python path to import strategy modules
parent_dir = os.path.join(os.path.dirname(__file__), '..')
sys.path.insert(0, parent_dir)

# Import refactored strategies
from strategy.macd_strategy import MACDStrategy
from strategy.rsi_strategy import RSIStrategy
from strategy.volume_strategy import VolumeStrategy
from strategy.moving_average_strategy import MovingAverageStrategy
from strategy.bollinger_bands_strategy import BollingerBandsStrategy
from strategy.overnight_holding_strategy import OvernightHoldingStrategy
from strategy.ema_strategy import EMAStrategy
from strategy.kdj_strategy import KDJStrategy
from strategy.support_resistance_strategy import SupportResistanceStrategy
from strategy.base_strategy import StrategyResult

def create_sample_data():
    """Create sample stock data for testing."""
    # Create date range
    end_date = datetime.now()
    start_date = end_date - timedelta(days=100)
    dates = pd.date_range(start=start_date, end=end_date, freq='D')

    # Create sample price data with some trends
    np.random.seed(42)  # For reproducible results
    prices = 100 + np.cumsum(np.random.randn(len(dates)) * 0.5)

    # Create sample volume data
    volumes = np.random.randint(1000, 10000, len(dates))

    # Create DataFrame
    data = pd.DataFrame({
        'date': dates,
        'open': prices + np.random.randn(len(dates)) * 0.1,
        'high': prices + np.abs(np.random.randn(len(dates)) * 0.2),
        'low': prices - np.abs(np.random.randn(len(dates)) * 0.2),
        'close': prices,
        'volume': volumes
    })

    # Set date as index
    data.set_index('date', inplace=True)

    return data

def validate_strategy(strategy_class, data, strategy_name):
    """Validate a strategy and print results."""
    print(f"\n=== Testing {strategy_name} ===")

    try:
        # Create strategy instance
        strategy = strategy_class(data)

        # Analyze data
        result = strategy.analyze()

        # Print results
        print(f"Signal: {result.signal}")
        print(f"Description: {result.description}")
        print(f"Strength: {result.strength}")
        print(f"Confidence: {result.confidence}")
        print(f"Metadata: {result.metadata}")

        # Verify result type
        assert isinstance(result, StrategyResult), f"{strategy_name} should return StrategyResult"
        assert isinstance(result.signal, str), f"{strategy_name} signal should be string"
        assert isinstance(result.description, str), f"{strategy_name} description should be string"
        assert isinstance(result.strength, (int, float)), f"{strategy_name} strength should be numeric"
        assert isinstance(result.confidence, (int, float)), f"{strategy_name} confidence should be numeric"

        print(f"✓ {strategy_name} test passed")
        return True

    except Exception as e:
        print(f"✗ {strategy_name} test failed: {e}")
        return False

def main():
    """Main test function."""
    print("Testing refactored strategies...")

    # Create sample data
    data = create_sample_data()
    print(f"Created sample data with {len(data)} rows")

    # Test strategies
    strategies = [
        (MACDStrategy, "MACD Strategy"),
        (RSIStrategy, "RSI Strategy"),
        (VolumeStrategy, "Volume Strategy"),
        (MovingAverageStrategy, "Moving Average Strategy"),
        (BollingerBandsStrategy, "Bollinger Bands Strategy"),
        (OvernightHoldingStrategy, "Overnight Holding Strategy"),
        (EMAStrategy, "EMA Strategy"),
        (KDJStrategy, "KDJ Strategy"),
        (SupportResistanceStrategy, "Support Resistance Strategy")
    ]

    passed = 0
    total = len(strategies)

    for strategy_class, name in strategies:
        if validate_strategy(strategy_class, data, name):
            passed += 1

    print(f"\n=== Test Summary ===")
    print(f"Passed: {passed}/{total}")
    print(f"Failed: {total - passed}/{total}")

    if passed == total:
        print("✓ All tests passed!")
        return 0
    else:
        print("✗ Some tests failed!")
        return 1

if __name__ == "__main__":
    exit(main())
