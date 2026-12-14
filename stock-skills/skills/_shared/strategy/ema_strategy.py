from strategy.base_strategy import BaseStrategy, StrategyResult
import pandas as pd
import numpy as np
from lib.data_utils import normalize_column_names

class EMAStrategy(BaseStrategy):
    """
    Exponential Moving Average (EMA) Strategy
    
    This strategy compares a short-term EMA with a long-term EMA to generate trading signals:
    - Buy signal when short-term EMA crosses above the long-term EMA
    - Sell signal when short-term EMA crosses below the long-term EMA
    """
    
    def __init__(self, df, short_window=12, long_window=26):
        # Normalize column names first
        normalized_data = normalize_column_names(df) if df is not None else None
        super().__init__(normalized_data)
        self.short_window = short_window
        self.long_window = long_window
        
    def apply_strategy(self) -> StrategyResult:
        """Apply the EMA crossover strategy to the stock data and return a standardized result."""
        if self.data is None or len(self.data) < self.long_window:
            return StrategyResult(
                signal="Hold",
                description="Insufficient data for EMA analysis",
                confidence=0.0
            )
            
        try:
            # Make sure we have the required columns
            if 'close' not in self.data.columns:
                return StrategyResult(
                    signal="Hold",
                    description="Missing required close price data",
                    confidence=0.0
                )
                
            # Calculate EMAs
            self.data['short_ema'] = self.data['close'].ewm(span=self.short_window, adjust=False).mean()
            self.data['long_ema'] = self.data['close'].ewm(span=self.long_window, adjust=False).mean()
            
            # Calculate crossover signals
            self.data['signal'] = 0
            self.data.loc[self.data['short_ema'] > self.data['long_ema'], 'signal'] = 1  # Bullish
            self.data.loc[self.data['short_ema'] < self.data['long_ema'], 'signal'] = -1  # Bearish
            
            # Generate crossover signals
            self.data['position_change'] = self.data['signal'].diff()
            
            # Get most recent data point
            recent_data = self.data.iloc[-1]
            
            # Check for a recent crossover (within the last 3 days)
            for i in range(min(3, len(self.data))):
                if self.data.iloc[-(i+1)]['position_change'] == 2:  # Bullish crossover
                    return StrategyResult(
                        signal="Buy",
                        description=f"EMA{self.short_window} crossed above EMA{self.long_window}",
                        strength=0.7,
                        confidence=0.8,
                        metadata={
                            'short_ema': float(recent_data['short_ema']),
                            'long_ema': float(recent_data['long_ema'])
                        }
                    )
                elif self.data.iloc[-(i+1)]['position_change'] == -2:  # Bearish crossover
                    return StrategyResult(
                        signal="Sell",
                        description=f"EMA{self.short_window} crossed below EMA{self.long_window}",
                        strength=-0.7,
                        confidence=0.8,
                        metadata={
                            'short_ema': float(recent_data['short_ema']),
                            'long_ema': float(recent_data['long_ema'])
                        }
                    )
            
            # If no recent crossover, return current position
            if recent_data['signal'] == 1:
                return StrategyResult(
                    signal="Hold",
                    description=f"Bullish trend (EMA{self.short_window} above EMA{self.long_window})",
                    strength=0.3,
                    confidence=0.6,
                    metadata={
                        'short_ema': float(recent_data['short_ema']),
                        'long_ema': float(recent_data['long_ema'])
                    }
                )
            elif recent_data['signal'] == -1:
                return StrategyResult(
                    signal="Hold",
                    description=f"Bearish trend (EMA{self.short_window} below EMA{self.long_window})",
                    strength=-0.3,
                    confidence=0.6,
                    metadata={
                        'short_ema': float(recent_data['short_ema']),
                        'long_ema': float(recent_data['long_ema'])
                    }
                )
            else:
                return StrategyResult(
                    signal="Hold",
                    description="Neutral EMA position",
                    strength=0.0,
                    confidence=0.4,
                    metadata={
                        'short_ema': float(recent_data['short_ema']),
                        'long_ema': float(recent_data['long_ema'])
                    }
                )
                
        except Exception as e:
            return StrategyResult(
                signal="Hold",
                description=f"Error in EMA analysis: {str(e)}",
                confidence=0.0
            )
    
    def fallback_signal(self) -> StrategyResult:
        """Fallback signal when strategy cannot be applied."""
        try:
            # Simple trend following based on last 5 days if we have enough data
            if self.data is not None and len(self.data) >= 5 and 'close' in self.data.columns:
                close_values = self.data['close'].tail(5).values
                if close_values[-1] > close_values[0]:
                    return StrategyResult(
                        signal="Hold",
                        description="Fallback: Trend Up",
                        strength=0.2,
                        confidence=0.5
                    )
                elif close_values[-1] < close_values[0]:
                    return StrategyResult(
                        signal="Hold",
                        description="Fallback: Trend Down",
                        strength=-0.2,
                        confidence=0.5
                    )
            return StrategyResult(
                signal="Hold",
                description="Fallback: Neutral",
                strength=0.0,
                confidence=0.3
            )
        except Exception as e:
            return StrategyResult(
                signal="Hold",
                description=f"Fallback error: {str(e)}",
                confidence=0.0
            )
