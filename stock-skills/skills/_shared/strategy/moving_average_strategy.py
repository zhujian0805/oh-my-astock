"""Moving Average Strategy."""

import pandas as pd
from strategy.base_strategy import BaseStrategy, StrategyResult
from lib.data_utils import normalize_column_names

class MovingAverageStrategy(BaseStrategy):
    """Strategy based on moving average crossovers."""
    
    def __init__(self, data: pd.DataFrame, short_window: int = 10, long_window: int = 50):
        # Normalize column names first
        normalized_data = normalize_column_names(data) if data is not None else None
        super().__init__(normalized_data)
        self.short_window = short_window
        self.long_window = long_window
    
    def prepare_data(self):
        """Prepare data and calculate moving averages."""
        # Ensure we have enough data
        if not self.validate_data(['close'], self.long_window + 5):
            return
            
        # Calculate moving averages
        self.data['short_ma'] = self.data['close'].rolling(window=self.short_window).mean()
        self.data['long_ma'] = self.data['close'].rolling(window=self.long_window).mean()
    
    def apply_strategy(self) -> StrategyResult:
        """Apply moving average crossover strategy."""
        # Check if we have enough data
        if not self.validate_data(['close'], self.long_window + 5):
            return StrategyResult(
                signal="Hold",
                description="Insufficient data for MA analysis",
                confidence=0.0
            )
            
        # Get the most recent data points
        latest = self.data.iloc[-1]
        prev = self.data.iloc[-2]
        
        # Check for crossovers
        if pd.isna(latest['short_ma']) or pd.isna(latest['long_ma']) or \
           pd.isna(prev['short_ma']) or pd.isna(prev['long_ma']):
            return StrategyResult(
                signal="Hold",
                description="Insufficient moving average data",
                confidence=0.0
            )
        
        # Check for crossover
        current_short_above_long = latest['short_ma'] > latest['long_ma']
        previous_short_above_long = prev['short_ma'] > prev['long_ma']
        
        # Golden cross (bullish)
        if not previous_short_above_long and current_short_above_long:
            return StrategyResult(
                signal="Buy",
                description=f"Golden cross: MA{self.short_window} crossed above MA{self.long_window}",
                strength=0.7,
                confidence=0.8
            )
        # Death cross (bearish)
        elif previous_short_above_long and not current_short_above_long:
            return StrategyResult(
                signal="Sell",
                description=f"Death cross: MA{self.short_window} crossed below MA{self.long_window}",
                strength=-0.7,
                confidence=0.8
            )
        # Continue trend
        elif current_short_above_long:
            return StrategyResult(
                signal="Buy",
                description=f"Bullish trend: MA{self.short_window} above MA{self.long_window}",
                strength=0.4,
                confidence=0.6
            )
        else:
            return StrategyResult(
                signal="Sell",
                description=f"Bearish trend: MA{self.short_window} below MA{self.long_window}",
                strength=-0.4,
                confidence=0.6
            )
    
    def fallback_signal(self) -> StrategyResult:
        """Fallback signal based on simple price comparison with moving average."""
        if not self.validate_data(['close'], self.long_window):
            return StrategyResult(
                signal="Hold",
                description="Insufficient data for MA analysis",
                confidence=0.0
            )
            
        latest = self.data.iloc[-1]
        long_ma = self.data['long_ma'].iloc[-1]
        
        if pd.isna(long_ma):
            return StrategyResult(
                signal="Hold",
                description="Insufficient moving average data",
                confidence=0.0
            )
        
        if latest['close'] > long_ma:
            return StrategyResult(
                signal="Buy",
                description="Fallback: Price above long-term moving average",
                strength=0.3,
                confidence=0.5
            )
        elif latest['close'] < long_ma:
            return StrategyResult(
                signal="Sell",
                description="Fallback: Price below long-term moving average",
                strength=-0.3,
                confidence=0.5
            )
        else:
            return StrategyResult(
                signal="Hold",
                description="Fallback: Price at long-term moving average",
                strength=0.0,
                confidence=0.3
            )