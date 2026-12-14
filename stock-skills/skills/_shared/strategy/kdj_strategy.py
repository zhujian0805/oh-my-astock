from strategy.base_strategy import BaseStrategy, StrategyResult
import pandas as pd
import numpy as np
from typing import Optional
from lib.data_utils import normalize_column_names

class KDJStrategy(BaseStrategy):
    """
    KDJ (Stochastic Oscillator) Strategy.
    
    This strategy generates signals based on the KDJ indicator:
    - Buy when K crosses above D (bullish crossover)
    - Sell when K crosses below D (bearish crossover)
    - Additional signals based on overbought/oversold conditions
    """
    
    def __init__(self, data: pd.DataFrame, period: int = 9, 
                signal_k: int = 3, signal_d: int = 3,
                overbought: int = 80, oversold: int = 20):
        """
        Initialize the KDJ strategy with stock data.
        
        Args:
            data: DataFrame with stock price data
            period: Look-back period for calculating %K
            signal_k: Smoothing for %K
            signal_d: Smoothing for %D
            overbought: Threshold for overbought condition
            oversold: Threshold for oversold condition
        """
        # Normalize column names first
        normalized_data = normalize_column_names(data) if data is not None else None
        super().__init__(normalized_data)
        self.period = period
        self.signal_k = signal_k
        self.signal_d = signal_d
        self.overbought = overbought
        self.oversold = oversold
        if self.data is not None:
            self._prepare_data()
        
    def _prepare_data(self):
        """Prepare data and calculate KDJ indicators."""
        # Ensure required columns exist and are lowercase
        required_columns = ['high', 'low', 'close']
        for col in required_columns:
            if col not in self.data.columns and col.capitalize() in self.data.columns:
                self.data[col] = self.data[col.capitalize()]
        
        # Calculate KDJ
        low_min = self.data['low'].rolling(window=self.period).min()
        high_max = self.data['high'].rolling(window=self.period).max()
        
        # Calculate K% (raw)
        self.data['rsv'] = 100 * ((self.data['close'] - low_min) / 
                                (high_max - low_min + 1e-10))  # Add small value to avoid division by zero
        
        # Calculate K, D, and J with smoothing
        self.data['k'] = self.data['rsv'].rolling(window=self.signal_k).mean()
        self.data['d'] = self.data['k'].rolling(window=self.signal_d).mean()
        self.data['j'] = 3 * self.data['k'] - 2 * self.data['d']
        
        # Calculate crossovers
        self.data['k_above_d'] = (self.data['k'] > self.data['d']).astype(int)
        self.data['k_cross_above_d'] = (self.data['k_above_d'].diff() == 1).astype(int)
        self.data['k_cross_below_d'] = (self.data['k_above_d'].diff() == -1).astype(int)
        
    def apply_strategy(self) -> StrategyResult:
        """Apply the KDJ strategy to the data and return a standardized result."""
        # Check if we have enough data
        if self.data is None or len(self.data) < self.period + max(self.signal_k, self.signal_d):
            return StrategyResult(
                signal="Hold",
                description="Insufficient data for KDJ analysis",
                confidence=0.0
            )
            
        # Get the most recent values
        last_k = self.data['k'].iloc[-1]
        last_d = self.data['d'].iloc[-1]
        last_j = self.data['j'].iloc[-1]
        
        # Check for recent crossovers (last 3 bars)
        recent_data = self.data.iloc[-3:]
        k_cross_above = recent_data['k_cross_above_d'].sum() > 0
        k_cross_below = recent_data['k_cross_below_d'].sum() > 0
        
        # Decision logic
        if k_cross_above:
            # K crossed above D recently - bullish signal
            return StrategyResult(
                signal="Buy",
                description=f"K({last_k:.2f}) crossed above D({last_d:.2f})",
                strength=0.7,
                confidence=0.8,
                metadata={
                    'k': float(last_k),
                    'd': float(last_d),
                    'j': float(last_j)
                }
            )
        elif k_cross_below:
            # K crossed below D recently - bearish signal
            return StrategyResult(
                signal="Sell",
                description=f"K({last_k:.2f}) crossed below D({last_d:.2f})",
                strength=-0.7,
                confidence=0.8,
                metadata={
                    'k': float(last_k),
                    'd': float(last_d),
                    'j': float(last_j)
                }
            )
        elif last_k < self.oversold and last_k > last_d:
            # Oversold territory with K rising above D - potential buy
            return StrategyResult(
                signal="Buy",
                description=f"Oversold (K:{last_k:.2f}, D:{last_d:.2f})",
                strength=0.5,
                confidence=0.6,
                metadata={
                    'k': float(last_k),
                    'd': float(last_d),
                    'j': float(last_j)
                }
            )
        elif last_k > self.overbought and last_k < last_d:
            # Overbought territory with K falling below D - potential sell
            return StrategyResult(
                signal="Sell",
                description=f"Overbought (K:{last_k:.2f}, D:{last_d:.2f})",
                strength=-0.5,
                confidence=0.6,
                metadata={
                    'k': float(last_k),
                    'd': float(last_d),
                    'j': float(last_j)
                }
            )
        else:
            # No clear signal
            return StrategyResult(
                signal="Hold",
                description=f"K:{last_k:.2f}, D:{last_d:.2f}, J:{last_j:.2f}",
                strength=0.0,
                confidence=0.4,
                metadata={
                    'k': float(last_k),
                    'd': float(last_d),
                    'j': float(last_j)
                }
            )
            
    def fallback_signal(self) -> StrategyResult:
        """
        Provide a fallback signal when normal signal generation fails.
        
        Returns:
            StrategyResult: Fallback signal based on available data with context
        """
        # If we have some KDJ data but not enough for crossover detection
        if (self.data is not None and 
            'k' in self.data.columns and 
            'd' in self.data.columns and 
            not self.data['k'].isna().all()):
            last_valid_k = self.data['k'].dropna().iloc[-1]
            last_valid_d = self.data['d'].dropna().iloc[-1]
            
            if last_valid_k > last_valid_d:
                return StrategyResult(
                    signal="Buy",
                    description=f"Fallback: K({last_valid_k:.2f}) > D({last_valid_d:.2f})",
                    strength=0.3,
                    confidence=0.5,
                    metadata={
                        'k': float(last_valid_k),
                        'd': float(last_valid_d)
                    }
                )
            elif last_valid_k < last_valid_d:
                return StrategyResult(
                    signal="Sell",
                    description=f"Fallback: K({last_valid_k:.2f}) < D({last_valid_d:.2f})",
                    strength=-0.3,
                    confidence=0.5,
                    metadata={
                        'k': float(last_valid_k),
                        'd': float(last_valid_d)
                    }
                )
        
        return StrategyResult(
            signal="Hold",
            description="Fallback: insufficient KDJ data",
            confidence=0.0
        )
