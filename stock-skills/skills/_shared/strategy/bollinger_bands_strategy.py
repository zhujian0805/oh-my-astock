"""Bollinger Bands Strategy."""

import pandas as pd
import numpy as np
from strategy.base_strategy import BaseStrategy, StrategyResult
from lib.data_utils import normalize_column_names
import logging

class BollingerBandsStrategy(BaseStrategy):
    """
    Strategy that uses Bollinger Bands to generate trading signals.
    
    Bollinger Bands consist of:
    - A middle band (20-day SMA)
    - An upper band (middle band + 2 standard deviations)
    - A lower band (middle band - 2 standard deviations)
    
    Enhanced signal generation:
    - Buy signals: price bounces off lower band, price breaks above upper band with volume
    - Sell signals: price falls from upper band, price breaks below lower band with volume
    - Uses band squeeze and RSI for additional confirmation
    - Provides granular signal classifications
    """
    
    def __init__(self, data: pd.DataFrame, timeperiod: int = 20, num_std: int = 2):
        """
        Initialize the Bollinger Bands strategy with stock data.
        
        Args:
            data: DataFrame with stock price data
            timeperiod: Period for calculating Bollinger Bands
            num_std: Number of standard deviations for bands
        """
        # Normalize column names first
        normalized_data = normalize_column_names(data) if data is not None else None
        super().__init__(normalized_data)
        self.timeperiod = timeperiod
        self.num_std = num_std
        self.logger = logging.getLogger(f"{__name__}.{self.__class__.__name__}")
    
    def prepare_data(self):
        """Prepare data and calculate Bollinger Bands indicators."""
        # Ensure we have enough data
        if not self.validate_data(['close'], self.timeperiod + 5):
            return
            
        # Calculate Bollinger Bands using TA-Lib
        try:
            import talib
            self.logger.debug(f"Calculating Bollinger Bands with timeperiod={self.timeperiod}, std={self.num_std}")
            upper, middle, lower = talib.BBANDS(
                self.data['close'],
                timeperiod=self.timeperiod,
                nbdevup=self.num_std,
                nbdevdn=self.num_std,
                matype=0  # Simple Moving Average
            )
            
            # Add bands to the dataframe
            self.data['bb_upper'] = upper
            self.data['bb_middle'] = middle
            self.data['bb_lower'] = lower
            
            # Calculate band width for squeeze detection
            self.data['bb_width'] = (self.data['bb_upper'] - self.data['bb_lower']) / self.data['bb_middle']
            
            # Calculate RSI for momentum confirmation
            self.logger.debug("Calculating RSI with timeperiod=14")
            self.data['rsi'] = talib.RSI(self.data['close'], timeperiod=14)
            
            # Check if volume data is available
            if 'volume' in self.data.columns:
                # Calculate average volume
                self.data['vol_avg'] = self.data['volume'].rolling(window=20).mean()
                self.data['vol_ratio'] = self.data['volume'] / self.data['vol_avg']
                
        except ImportError:
            self.logger.warning("TA-Lib not available for Bollinger Bands calculation - will use fallback")
            # We'll handle this in apply_strategy by returning a fallback signal
            pass
    
    def apply_strategy(self) -> StrategyResult:
        """Apply Bollinger Bands strategy to the stock data and return a standardized result."""
        # Check if we have enough data
        if not self.validate_data(['close'], self.timeperiod + 5):
            return StrategyResult(
                signal="Hold",
                description="Insufficient data for Bollinger Bands analysis",
                confidence=0.0
            )
            
        # Check if TA-Lib is available by trying to import it
        try:
            import talib
        except ImportError:
            self.logger.warning("TA-Lib not available - using fallback signal")
            return self.fallback_signal()
            
        try:
            # Make sure the data is sorted by date (ascending)
            self.data = self.data.sort_index()
            self.logger.debug(f"Data sorted by date, range: {self.data.index.min()} to {self.data.index.max()}")
            
            # Check if we have calculated the bands
            if 'bb_upper' not in self.data.columns or 'bb_middle' not in self.data.columns or 'bb_lower' not in self.data.columns:
                self.logger.error("Bollinger Bands not calculated properly")
                return self.fallback_signal()
            
            # Check if RSI is calculated
            if 'rsi' not in self.data.columns:
                self.logger.error("RSI not calculated properly")
                return self.fallback_signal()
            
            # Check if volume data is available
            has_volume = 'volume' in self.data.columns
            self.logger.debug(f"Volume data available: {has_volume}")
            
            # Set default volume indicators
            high_volume = False
            
            # Process volume data if available
            if has_volume:
                # Check if volume ratio is calculated
                if 'vol_ratio' not in self.data.columns:
                    # Calculate average volume
                    self.data['vol_avg'] = self.data['volume'].rolling(window=20).mean()
                    self.data['vol_ratio'] = self.data['volume'] / self.data['vol_avg']
                
                # Get the most recent 5 days of data
                recent_data = self.data.tail(5).copy()
                latest = recent_data.iloc[-1]
                
                # Check for volume confirmation
                high_volume = latest['vol_ratio'] > 1.5
                self.logger.debug(f"Latest volume ratio: {latest['vol_ratio']:.2f}, high volume: {high_volume}")
            
            # Get the most recent 5 days of data
            recent_data = self.data.tail(5).copy()
            latest = recent_data.iloc[-1]
            
            # Detect band squeeze (when bands narrow)
            is_squeeze = self.data['bb_width'].iloc[-1] < self.data['bb_width'].iloc[-20:].mean() * 0.85
            self.logger.debug(f"Band squeeze detected: {is_squeeze}")
            
            # Log key metrics for debugging
            self.logger.debug(f"Latest price: {latest['close']}, RSI: {latest['rsi']}")
            self.logger.debug(f"Upper band: {latest['bb_upper']}, Middle band: {latest['bb_middle']}, Lower band: {latest['bb_lower']}")
            
            # STRONG BUY Conditions - modified to work without volume if necessary
            if (recent_data['close'].iloc[0] < recent_data['bb_lower'].iloc[0] and
                recent_data['close'].iloc[-1] > recent_data['bb_lower'].iloc[-1] and
                latest['rsi'] > 40 and (high_volume or not has_volume)):
                self.logger.info("STRONG BUY signal: Price bounced from lower Bollinger Band")
                signal = "Buy"  # Standardize to "Buy" instead of "Strong Buy"
                description = "Price bounced from lower Bollinger Band" + (" with volume" if has_volume and high_volume else "")
                strength = 0.9 if has_volume and high_volume else 0.7
                confidence = 0.9 if has_volume and high_volume else 0.7
                
            # BUY Conditions (Breakout above upper band)
            elif (recent_data['close'].iloc[-2] <= recent_data['bb_upper'].iloc[-2] and
                  latest['close'] > latest['bb_upper'] and
                  latest['rsi'] < 70 and (high_volume or not has_volume)):
                self.logger.info("BUY signal: Breakout above upper Bollinger Band")
                signal = "Buy" 
                description = "Breakout above upper Bollinger Band" + (" with volume" if has_volume and high_volume else "")
                strength = 0.8 if has_volume and high_volume else 0.6
                confidence = 0.8 if has_volume and high_volume else 0.6
                
            # BUY Conditions (Squeeze followed by upward movement) - without volume check if no volume data
            elif (is_squeeze and
                  latest['close'] > latest['bb_middle'] and
                  latest['rsi'] > 50 and (high_volume or not has_volume)):
                self.logger.info("BUY signal: Bollinger Band squeeze with upward price movement")
                signal = "Buy"
                description = "Bollinger Band squeeze with upward price movement" + (" and volume" if has_volume and high_volume else "")
                strength = 0.7 if has_volume and high_volume else 0.5
                confidence = 0.7 if has_volume and high_volume else 0.5
                
            # STRONG SELL Conditions - modified to work without volume if necessary
            elif (recent_data['close'].iloc[0] > recent_data['bb_upper'].iloc[0] and
                  recent_data['close'].iloc[-1] < recent_data['bb_upper'].iloc[-1] and
                  latest['rsi'] < 60 and (high_volume or not has_volume)):
                self.logger.info("STRONG SELL signal: Price dropped from upper Bollinger Band")
                signal = "Sell"  # Standardize to "Sell" instead of "Strong Sell"
                description = "Price dropped from upper Bollinger Band" + (" with volume" if has_volume and high_volume else "")
                strength = -0.9 if has_volume and high_volume else -0.7
                confidence = 0.9 if has_volume and high_volume else 0.7
                
            # SELL Conditions (Breakdown below lower band) - modified to work without volume if necessary
            elif (recent_data['close'].iloc[-2] >= recent_data['bb_lower'].iloc[-2] and
                  latest['close'] < latest['bb_lower'] and
                  latest['rsi'] > 30 and (high_volume or not has_volume)):
                self.logger.info("SELL signal: Breakdown below lower Bollinger Band")
                signal = "Sell"
                description = "Breakdown below lower Bollinger Band" + (" with volume" if has_volume and high_volume else "")
                strength = -0.8 if has_volume and high_volume else -0.6
                confidence = 0.8 if has_volume and high_volume else 0.6
                
            # SELL Conditions (Squeeze followed by downward movement) - without volume check if no volume data
            elif (is_squeeze and
                  latest['close'] < latest['bb_middle'] and
                  latest['rsi'] < 50 and (high_volume or not has_volume)):
                self.logger.info("SELL signal: Bollinger Band squeeze with downward price movement")
                signal = "Sell"
                description = "Bollinger Band squeeze with downward price movement" + (" and volume" if has_volume and high_volume else "")
                strength = -0.7 if has_volume and high_volume else -0.5
                confidence = 0.7 if has_volume and high_volume else 0.5
                
            # WEAK BUY Conditions
            elif (latest['close'] > latest['bb_middle'] * 1.01 and
                  latest['rsi'] > 50):
                self.logger.info("WEAK BUY signal: Price above middle band with positive momentum")
                signal = "Buy"
                description = "Price above middle band with positive momentum"
                strength = 0.4
                confidence = 0.5
                
            # WEAK SELL Conditions
            elif (latest['close'] < latest['bb_middle'] * 0.99 and
                  latest['rsi'] < 50):
                self.logger.info("WEAK SELL signal: Price below middle band with negative momentum")
                signal = "Sell"
                description = "Price below middle band with negative momentum"
                strength = -0.4
                confidence = 0.5
                
            # WATCH Condition (Band squeeze without clear direction)
            elif is_squeeze:
                self.logger.info("WATCH signal: Bollinger Band squeeze - potential breakout coming")
                signal = "Hold"
                description = "Bollinger Band squeeze - potential breakout coming"
                strength = 0.0
                confidence = 0.3
                
            # STRONG HOLD Condition
            else:
                self.logger.info("STRONG HOLD signal: Price within normal Bollinger Band range")
                signal = "Hold"
                description = "Price within normal Bollinger Band range"
                strength = 0.0
                confidence = 0.4
            
            # Create metadata for additional information
            metadata = {
                'bb_upper': float(latest['bb_upper']),
                'bb_middle': float(latest['bb_middle']),
                'bb_lower': float(latest['bb_lower']),
                'rsi': float(latest['rsi']),
                'price': float(latest['close']),
                'is_squeeze': bool(is_squeeze),
                'has_volume': bool(has_volume),
                'high_volume': bool(high_volume)
            }
            
            # Add volume data to metadata if available
            if has_volume:
                metadata['vol_ratio'] = float(latest['vol_ratio'])
            
            return StrategyResult(
                signal=signal,
                description=description,
                strength=strength,
                confidence=confidence,
                metadata=metadata
            )
                
        except Exception as e:
            self.logger.error(f"Error in Bollinger Bands strategy: {str(e)}", exc_info=True)
            raise e
    
    def fallback_signal(self) -> StrategyResult:
        """
        Provide a fallback signal when normal signal generation fails.
        
        Returns:
            StrategyResult: Fallback signal based on simple price trend
        """
        if not self.validate_data(['close'], 10):
            return StrategyResult(
                signal="Hold",
                description="Insufficient data for Bollinger Bands analysis",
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