"""Volume Analysis Strategy."""

import pandas as pd
import numpy as np
from strategy.base_strategy import BaseStrategy, StrategyResult
from lib.data_utils import normalize_column_names

class VolumeStrategy(BaseStrategy):
    """
    Volume Analysis Strategy.
    
    This strategy generates signals based on trading volume patterns:
    - Buy when volume increases along with rising prices (trend confirmation)
    - Sell when volume increases along with falling prices (trend confirmation)
    - Watch for divergences between price and volume
    - Analyze volume trends against historical averages
    """
    
    def __init__(self, data: pd.DataFrame, volume_window: int = 20, 
                 price_window: int = 10, volume_surge_factor: float = 1.5):
        """
        Initialize the volume strategy with stock data.
        
        Args:
            data: DataFrame with stock price and volume data
            volume_window: Window period for volume moving average
            price_window: Window period for price analysis
            volume_surge_factor: Factor to identify significant volume changes
        """
        # Normalize column names first
        normalized_data = normalize_column_names(data) if data is not None else None
        super().__init__(normalized_data)
        self.volume_window = volume_window
        self.price_window = price_window
        self.volume_surge_factor = volume_surge_factor
        self.vol_ratio = 1.0
        
    def prepare_data(self):
        """Prepare data and calculate volume indicators."""
        # Ensure we have enough data
        if not self.validate_data(['volume', 'close', 'high', 'low'], self.volume_window + 5):
            return
            
        # Calculate volume moving average (last 5 days excluding the most recent day)
        self.data['volume_ma'] = self.data['volume'].shift(1).rolling(window=5).mean()
        
        # Calculate relative volume (current volume / average volume)
        self.data['rel_volume'] = self.data['volume'] / self.data['volume_ma']
        
        # Calculate price changes
        self.data['price_change'] = self.data['close'].pct_change()
        
        # Calculate volume changes
        self.data['volume_change'] = self.data['volume'].pct_change()
        
        # Mark volume surges (when volume is much higher than average)
        self.data['volume_surge'] = self.data['rel_volume'] > self.volume_surge_factor
        
        # Calculate price trend direction over the price window
        self.data['price_trend'] = self.data['close'].diff(self.price_window)
        
        # Calculate volume trend (increasing or decreasing)
        self.data['volume_trend'] = self.data['volume'].diff(self.price_window)
        
        # Calculate price-volume relationship
        # 1: Price up, volume up (strong bullish)
        # 2: Price up, volume down (weak bullish)
        # 3: Price down, volume up (strong bearish)
        # 4: Price down, volume down (weak bearish)
        conditions = [
            (self.data['price_change'] > 0) & (self.data['volume_change'] > 0),
            (self.data['price_change'] > 0) & (self.data['volume_change'] <= 0),
            (self.data['price_change'] <= 0) & (self.data['volume_change'] > 0),
            (self.data['price_change'] <= 0) & (self.data['volume_change'] <= 0)
        ]
        choices = [1, 2, 3, 4]
        self.data['pv_relation'] = np.select(conditions, choices, default=0)
        
        # Calculate average volume ratio in up days vs down days
        up_days = self.data[self.data['price_change'] > 0]['volume']
        down_days = self.data[self.data['price_change'] < 0]['volume']
        
        if not up_days.empty and not down_days.empty:
            self.up_vol_avg = up_days.mean()
            self.down_vol_avg = down_days.mean()
            self.vol_ratio = self.up_vol_avg / self.down_vol_avg if self.down_vol_avg > 0 else 1.0
            
    def apply_strategy(self) -> StrategyResult:
        """
        Apply the volume analysis strategy to the data and return a standardized result.
        
        Returns:
            StrategyResult: Standardized result with signal and metadata
        """
        # Check if we have enough data
        if not self.validate_data(['volume', 'close'], self.volume_window + 5):
            return StrategyResult(
                signal="Hold",
                description="Insufficient data for volume analysis",
                confidence=0.0
            )
            
        # Get the most recent data points
        recent_data = self.data.tail(5).copy()
        latest = recent_data.iloc[-1]
        
        # Calculate average of recent price-volume relationships
        recent_pv_avg = recent_data['pv_relation'].mean()
        
        # Calculate how many days had volume surges in recent days
        recent_surges = recent_data['volume_surge'].sum()
        
        # Initialize variables that will be used in metadata
        price_change_pct = latest['price_change'] * 100 if 'price_change' in latest else 0.0
        
        # 1. Check for strong trend confirmation with volume
        if recent_pv_avg < 1.5:  # Closer to 1 (strong bullish)
            # Strong uptrend confirmed by volume
            if recent_surges >= 2 and self.vol_ratio > 1.2:
                strength = 0.7
                confidence = 0.8
                description = f"Strong bullish: Price rises with increasing volume, vol ratio: {self.vol_ratio:.2f}"
                signal = "Buy"
            else:
                strength = 0.4
                confidence = 0.6
                description = "Bullish: Price rises with volume"
                signal = "Buy"
                
        elif recent_pv_avg > 2.7:  # Closer to 3 (strong bearish)
            # Strong downtrend confirmed by volume
            if recent_surges >= 2:
                strength = -0.7
                confidence = 0.8
                description = "Strong bearish: Price declines with increasing volume"
                signal = "Sell"
            else:
                strength = -0.4
                confidence = 0.6
                description = "Bearish: Price declines with volume"
                signal = "Sell"
                
        # 2. Check for volume surge after consolidation
        elif self._is_consolidating() and latest['rel_volume'] > 2.0:
            if latest['price_change'] > 0:
                strength = 0.6
                confidence = 0.7
                description = "Volume surge after price consolidation"
                signal = "Buy"
            else:
                strength = -0.6
                confidence = 0.7
                description = "Volume surge after price consolidation"
                signal = "Sell"
        else:
            # Default condition
            avg_volume_change = recent_data['volume_change'].mean() * 100
            price_direction = "up" if latest['price_change'] > 0 else "down"
            price_change_pct = latest['price_change'] * 100
            
            strength = 0.0
            confidence = 0.3
            description = (
                f"No significant volume pattern detected: "
                f"Current volume is {latest['rel_volume']:.2f}x avg, "
                f"Price moving {price_direction} ({price_change_pct:.2f}%), "
                f"Avg 5-day volume change: {avg_volume_change:.2f}%, "
                f"Up/Down volume ratio: {self.vol_ratio:.2f}"
            )
            signal = "Hold"
            
        return StrategyResult(
            signal=signal,
            description=description,
            strength=strength,
            confidence=confidence,
            metadata={
                'rel_volume': float(latest['rel_volume']),
                'price_change_pct': float(price_change_pct),
                'volume_surges': int(recent_surges),
                'vol_ratio': float(self.vol_ratio)
            }
        )
        
    def _is_consolidating(self) -> bool:
        """Check if price is consolidating."""
        if len(self.data) < 5:
            return False
        return self.data['close'].iloc[-5:-1].std() / self.data['close'].iloc[-5:-1].mean() < 0.02
    
    def fallback_signal(self) -> StrategyResult:
        """
        Provide a fallback signal when normal signal generation fails.
        
        Returns:
            StrategyResult: Fallback signal based on basic volume analysis
        """
        if not self.validate_data(['volume', 'close'], 10):
            return StrategyResult(
                signal="Hold",
                description="Insufficient data for volume analysis",
                confidence=0.0
            )
            
        # Simple volume-based signal using just the latest data point
        latest = self.data.iloc[-1]
        
        if 'rel_volume' in self.data.columns and 'price_change' in self.data.columns:
            # Higher than normal volume
            if latest['rel_volume'] > 1.2:
                # Going with the price direction
                if latest['price_change'] > 0:
                    return StrategyResult(
                        signal="Buy",
                        description="Basic signal: Higher volume with price increase",
                        strength=0.4,
                        confidence=0.5
                    )
                elif latest['price_change'] < 0:
                    return StrategyResult(
                        signal="Sell",
                        description="Basic signal: Higher volume with price decrease",
                        strength=-0.4,
                        confidence=0.5
                    )
            else:
                return StrategyResult(
                    signal="Hold",
                    description="Basic signal: No significant volume pattern",
                    strength=0.0,
                    confidence=0.3
                )
        else:
            return StrategyResult(
                signal="Hold",
                description="Basic signal: Missing required data",
                confidence=0.0
            )