"""Moving Average Convergence Divergence (MACD) Strategy."""

import pandas as pd
import numpy as np
from typing import Optional
from strategy.base_strategy import BaseStrategy, StrategyResult
from lib.data_utils import normalize_column_names

class MACDStrategy(BaseStrategy):
    """
    Moving Average Convergence Divergence (MACD) Strategy.
    
    This strategy generates signals based on MACD crossovers and histogram patterns:
    - Buy when MACD line crosses above Signal line (bullish crossover)
    - Sell when MACD line crosses below Signal line (bearish crossover)
    - Additional signals based on histogram patterns and divergences
    - Default parameters are 12, 26, and 9
    """
    
    def __init__(self, data: pd.DataFrame, fast_period: int = 12, 
                 slow_period: int = 26, signal_period: int = 9):
        """
        Initialize the MACD strategy with stock data.
        
        Args:
            data: DataFrame with stock price data
            fast_period: Period for the fast EMA (default: 12)
            slow_period: Period for the slow EMA (default: 26)
            signal_period: Period for the signal line EMA (default: 9)
        """
        # Normalize column names first
        normalized_data = normalize_column_names(data) if data is not None else None
        super().__init__(normalized_data)
        self.fast_period = fast_period
        self.slow_period = slow_period
        self.signal_period = signal_period
        
    def prepare_data(self):
        """Prepare data and calculate MACD indicators."""
        # Ensure we have enough data
        if not self.validate_data(['close'], self.slow_period + self.signal_period):
            return
            
        # Ensure required columns exist with proper naming
        if 'close' not in self.data.columns:
            raise ValueError("No 'close' price column found in data")
        
        try:
            # Try using talib for MACD calculation (preferred method)
            import talib
            
            # Calculate MACD, Signal, and Histogram
            macd, signal, hist = talib.MACD(
                self.data['close'],
                fastperiod=self.fast_period,
                slowperiod=self.slow_period,
                signalperiod=self.signal_period
            )
            
            self.data['macd'] = macd
            self.data['macd_signal'] = signal
            self.data['macd_hist'] = hist
            
        except ImportError:
            # Fallback to manual calculation if talib is not available
            # Calculate fast EMA
            self.data['ema_fast'] = self.data['close'].ewm(
                span=self.fast_period, adjust=False).mean()
            
            # Calculate slow EMA
            self.data['ema_slow'] = self.data['close'].ewm(
                span=self.slow_period, adjust=False).mean()
            
            # Calculate MACD line
            self.data['macd'] = self.data['ema_fast'] - self.data['ema_slow']
            
            # Calculate signal line (EMA of MACD)
            self.data['macd_signal'] = self.data['macd'].ewm(
                span=self.signal_period, adjust=False).mean()
            
            # Calculate histogram
            self.data['macd_hist'] = self.data['macd'] - self.data['macd_signal']
        
        # Calculate crossovers
        self.data['macd_above_signal'] = (self.data['macd'] > self.data['macd_signal']).astype(int)
        self.data['bullish_crossover'] = (self.data['macd_above_signal'].diff() == 1).astype(int)
        self.data['bearish_crossover'] = (self.data['macd_above_signal'].diff() == -1).astype(int)
        
        # Calculate histogram direction changes
        self.data['hist_direction'] = np.sign(self.data['macd_hist'])
        self.data['hist_direction_change'] = self.data['hist_direction'].diff() != 0
    
    def apply_strategy(self) -> StrategyResult:
        """
        Apply the MACD strategy to the data and return a standardized result.
        
        Returns:
            StrategyResult: Standardized result with signal and metadata
        """
        # Check if we have enough data
        if not self.validate_data(['close'], self.slow_period + self.signal_period):
            return StrategyResult(
                signal="Hold",
                description="Insufficient data for MACD analysis",
                confidence=0.0
            )
        
        # Get the most recent complete data points
        recent_data = self.data.dropna().tail(5)
        
        if recent_data.empty:
            return StrategyResult(
                signal="Hold",
                description="No valid MACD data available",
                confidence=0.0
            )
        
        latest = recent_data.iloc[-1]
        
        # Check for recent crossovers (last 3 bars)
        bullish_cross = recent_data['bullish_crossover'].sum() > 0
        bearish_cross = recent_data['bearish_crossover'].sum() > 0
        
        # Get current MACD values
        macd_value = latest['macd']
        signal_value = latest['macd_signal']
        hist_value = latest['macd_hist']
        
        # Decision logic
        if bullish_cross:
            # MACD crossed above Signal line recently - bullish signal
            strength = 0.7
            confidence = 0.8
            description = f"Bullish MACD crossover (MACD: {macd_value:.4f}, Signal: {signal_value:.4f})"
            signal = "Buy"
            
        elif bearish_cross:
            # MACD crossed below Signal line recently - bearish signal
            strength = -0.7
            confidence = 0.8
            description = f"Bearish MACD crossover (MACD: {macd_value:.4f}, Signal: {signal_value:.4f})"
            signal = "Sell"
            
        elif macd_value > signal_value and hist_value > recent_data['macd_hist'].iloc[-2]:
            # MACD above Signal line and histogram increasing - continued bullish momentum
            strength = 0.5
            confidence = 0.7
            description = f"Bullish MACD momentum (MACD: {macd_value:.4f}, Signal: {signal_value:.4f})"
            signal = "Buy"
            
        elif macd_value < signal_value and hist_value < recent_data['macd_hist'].iloc[-2]:
            # MACD below Signal line and histogram decreasing - continued bearish momentum
            strength = -0.5
            confidence = 0.7
            description = f"Bearish MACD momentum (MACD: {macd_value:.4f}, Signal: {signal_value:.4f})"
            signal = "Sell"
            
        elif macd_value > signal_value:
            # MACD above Signal line - weak bullish condition
            strength = 0.2
            confidence = 0.4
            description = f"MACD above signal line (MACD: {macd_value:.4f}, Signal: {signal_value:.4f})"
            signal = "Hold"
            
        elif macd_value < signal_value:
            # MACD below Signal line - weak bearish condition
            strength = -0.2
            confidence = 0.4
            description = f"MACD below signal line (MACD: {macd_value:.4f}, Signal: {signal_value:.4f})"
            signal = "Hold"
            
        else:
            # No clear signal
            strength = 0.0
            confidence = 0.2
            description = "No clear MACD signal"
            signal = "Hold"
        
        # Check for divergence (additional insight)
        divergence_info = self._check_divergence(recent_data)
        if divergence_info:
            description += f" - {divergence_info}"
            # Adjust strength and confidence based on divergence
            if "Bullish" in divergence_info:
                strength = min(1.0, strength + 0.2)
                confidence = min(1.0, confidence + 0.1)
            elif "Bearish" in divergence_info:
                strength = max(-1.0, strength - 0.2)
                confidence = min(1.0, confidence + 0.1)
        
        return StrategyResult(
            signal=signal,
            description=description,
            strength=strength,
            confidence=confidence,
            metadata={
                'macd': float(macd_value),
                'signal': float(signal_value),
                'histogram': float(hist_value),
                'bullish_crossover': bool(bullish_cross),
                'bearish_crossover': bool(bearish_cross)
            }
        )
    
    def _check_divergence(self, recent_data: pd.DataFrame) -> Optional[str]:
        """
        Check for bullish or bearish divergence between price and MACD.
        
        Args:
            recent_data: Recent data points to analyze
            
        Returns:
            str: Divergence description or None if no divergence
        """
        # Need at least 5 data points to detect divergence
        if len(recent_data) < 5:
            return None
        
        # Look for price making lower lows while MACD makes higher lows (bullish divergence)
        price_trend = recent_data['close'].iloc[-1] < recent_data['close'].min()
        macd_trend = recent_data['macd'].iloc[-1] > recent_data['macd'].iloc[:-1].min()
        
        if price_trend and macd_trend:
            return "Bullish divergence detected"
        
        # Look for price making higher highs while MACD makes lower highs (bearish divergence)
        price_trend = recent_data['close'].iloc[-1] > recent_data['close'].max()
        macd_trend = recent_data['macd'].iloc[-1] < recent_data['macd'].iloc[:-1].max()
        
        if price_trend and macd_trend:
            return "Bearish divergence detected"
            
        return None
    
    def fallback_signal(self) -> StrategyResult:
        """
        Provide a fallback signal when normal signal generation fails.
        
        Returns:
            StrategyResult: Fallback signal based on simple price trend
        """
        if not self.validate_data(['close'], 10):
            return StrategyResult(
                signal="Hold",
                description="Insufficient data for MACD analysis",
                confidence=0.0
            )
        
        # Simple trend analysis as fallback
        recent_prices = self.data['close'].tail(10)
        first_half_avg = recent_prices.iloc[:5].mean()
        second_half_avg = recent_prices.iloc[5:].mean()
        
        if second_half_avg > first_half_avg * 1.02:  # 2% threshold
            return StrategyResult(
                signal="Buy",
                description="Fallback: rising price trend",
                strength=0.3,
                confidence=0.5
            )
        elif second_half_avg < first_half_avg * 0.98:  # 2% threshold
            return StrategyResult(
                signal="Sell",
                description="Fallback: falling price trend",
                strength=-0.3,
                confidence=0.5
            )
        else:
            return StrategyResult(
                signal="Hold",
                description="Fallback: sideways trend",
                strength=0.0,
                confidence=0.3
            )