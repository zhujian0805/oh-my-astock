"""Relative Strength Index (RSI) Strategy."""

import pandas as pd
from strategy.base_strategy import BaseStrategy, StrategyResult
from lib.data_utils import normalize_column_names

class RSIStrategy(BaseStrategy):
    """Strategy based on RSI indicator."""
    
    def __init__(self, data: pd.DataFrame, period: int = 14, overbought: int = 70, oversold: int = 30):
        # Normalize column names first
        normalized_data = normalize_column_names(data) if data is not None else None
        super().__init__(normalized_data)
        self.period = period
        self.overbought = overbought
        self.oversold = oversold
    
    def prepare_data(self):
        """Prepare data and calculate RSI."""
        # Ensure we have enough data
        if not self.validate_data(['close'], self.period + 10):
            return
            
        try:
            import talib
            # Calculate RSI
            self.data['rsi'] = talib.RSI(self.data['close'], timeperiod=self.period)
        except ImportError:
            # Fallback calculation
            delta = self.data['close'].diff()
            gain = (delta.where(delta > 0, 0)).rolling(window=self.period).mean()
            loss = (-delta.where(delta < 0, 0)).rolling(window=self.period).mean()
            rs = gain / loss
            self.data['rsi'] = 100 - (100 / (1 + rs))
    
    def apply_strategy(self) -> StrategyResult:
        """Apply RSI strategy."""
        # Check if we have enough data
        if not self.validate_data(['close'], self.period + 10):
            return StrategyResult(
                signal="Hold",
                description="Insufficient data for RSI analysis",
                confidence=0.0
            )
            
        # Get the most recent complete data point
        latest = self.data.dropna().iloc[-1]
        
        # Generate signal based on RSI values
        if latest['rsi'] > self.overbought:
            return StrategyResult(
                signal="Sell",
                description=f"RSI: {latest['rsi']:.2f} > {self.overbought} (overbought)",
                strength=-0.6,
                confidence=0.8
            )
        elif latest['rsi'] < self.oversold:
            return StrategyResult(
                signal="Buy",
                description=f"RSI: {latest['rsi']:.2f} < {self.oversold} (oversold)",
                strength=0.6,
                confidence=0.8
            )
        else:
            return StrategyResult(
                signal="Hold",
                description=f"RSI: {latest['rsi']:.2f} (neutral)",
                strength=0.0,
                confidence=0.4
            )
    
    def fallback_signal(self) -> StrategyResult:
        """Special fallback logic for RSI strategy that doesn't require talib."""
        try:
            if not self.validate_data(['close'], self.period + 10):
                return StrategyResult(
                    signal="Hold",
                    description="Insufficient data for RSI analysis",
                    confidence=0.0
                )
                
            # Simplified RSI-like logic
            recent_data = self.data.tail(min(self.period + 10, len(self.data)))
            
            # Count gains vs losses in recent periods
            gains = sum(1 for i in range(1, len(recent_data)) 
                      if recent_data['close'].iloc[-i] > recent_data['close'].iloc[-(i+1)])
            
            # Calculate a simple strength ratio (0-1 value)
            strength = gains / (len(recent_data) - 1)
            
            # Convert to an RSI-like scale (0-100)
            pseudo_rsi = strength * 100
            
            if pseudo_rsi > self.overbought:
                return StrategyResult(
                    signal="Sell",
                    description=f"Fallback RSI: {pseudo_rsi:.2f} > {self.overbought}",
                    strength=-0.5,
                    confidence=0.6
                )
            elif pseudo_rsi < self.oversold:
                return StrategyResult(
                    signal="Buy",
                    description=f"Fallback RSI: {pseudo_rsi:.2f} < {self.oversold}",
                    strength=0.5,
                    confidence=0.6
                )
            else:
                return StrategyResult(
                    signal="Hold",
                    description=f"Fallback RSI: {pseudo_rsi:.2f}",
                    strength=0.0,
                    confidence=0.3
                )
        except Exception:
            # If special fallback fails, use the base fallback
            return super().fallback_signal()