from strategy.base_strategy import BaseStrategy, StrategyResult
import pandas as pd
import numpy as np
from typing import Optional, List, Dict, Tuple
from lib.data_utils import normalize_column_names

# Import fetcher with error handling
try:
    from lib.fetchers import RealtimeFetcher
    FETCHER_AVAILABLE = True
except ImportError:
    RealtimeFetcher = None
    FETCHER_AVAILABLE = False

class OvernightHoldingStrategy(BaseStrategy):
    """
    Overnight Stock Holding Strategy (一夜持股法)
    
    This strategy is designed for buying stocks in the afternoon and selling them the next day.
    It follows these 8 key steps:
    1. Check price fluctuation ranking (look for stocks with 3-5% swing)
    2. Check volume ratio ranking (eliminate stocks with volume ratio < 1)
    3. Check turnover rate (eliminate stocks with turnover < 5% or > 10%)
    4. Check market value (eliminate stocks with market cap < 50B or > 200B)
    5. Check trading volume (look for stocks with increasing volume pattern)
    6. Check K-line pattern (look for upward scattered pattern)
    7. Check hourly chart (look for stocks showing strength in intraday charts)
    8. Check moving average line (look for stocks breaking above MA at around 14:30)
    """
    
    def __init__(self, data: pd.DataFrame, market_value: float = None, 
                 swing_min: float = 0.03, swing_max: float = 0.05,
                 turnover_min: float = 0.05, turnover_max: float = 0.10,
                 market_value_min: float = 50, market_value_max: float = 200):
        """
        Initialize the Overnight Holding Strategy with stock data.
        
        Args:
            data: DataFrame with stock price and volume data
            market_value: Market capitalization in billions
            swing_min: Minimum acceptable price swing percentage (default: 3%)
            swing_max: Maximum acceptable price swing percentage (default: 5%)  
            turnover_min: Minimum turnover rate (default: 5%)
            turnover_max: Maximum turnover rate (default: 10%)
            market_value_min: Minimum market cap in billions (default: 50B)
            market_value_max: Maximum market cap in billions (default: 200B)
        """
        # Normalize column names first
        normalized_data = normalize_column_names(data) if data is not None else None
        super().__init__(normalized_data)
        self.market_value = market_value  # in billions
        self.swing_min = swing_min
        self.swing_max = swing_max
        self.turnover_min = turnover_min
        self.turnover_max = turnover_max
        self.market_value_min = market_value_min
        self.market_value_max = market_value_max
        self.criteria_results = {}
    
    def prepare_data(self):
        """Prepare and validate the data for analysis."""
        # Ensure required columns exist with proper naming
        required_columns = ['open', 'high', 'low', 'close', 'volume']
        
        # Check for Chinese column names and convert if needed
        chinese_map = {
            '开盘': 'open', '最高': 'high', '最低': 'low', 
            '收盘': 'close', '成交量': 'volume', '成交额': 'amount',
            '总市值': 'market_value', '换手率': 'turnover_rate'
        }
        
        for cn_col, en_col in chinese_map.items():
            if cn_col in self.data.columns and en_col not in self.data.columns:
                self.data[en_col] = self.data[cn_col]
        
        # Extract market value from data if available and not provided
        if 'market_value' in self.data.columns and self.market_value is None:
            # 总市值 is in Yuan, convert to billions
            self.market_value = self.data['market_value'].iloc[-1] / 1_000_000_000
        
        # If market_value is still None, try to fetch it from realtime data
        if self.market_value is None and FETCHER_AVAILABLE:
            try:
                # Get the stock code from the last row of the dataframe
                if '股票代码' in self.data.columns:
                    stock_code = self.data['股票代码'].iloc[-1]
                elif 'stock_code' in self.data.columns:
                    stock_code = self.data['stock_code'].iloc[-1]
                else:
                    stock_code = None
                    
                if stock_code:
                    # Fetch realtime data for the stock using the correct method
                    fetcher = RealtimeFetcher()
                    realtime_df = fetcher.get_realtime_data(symbol=stock_code)
                    
                    # Extract market value from the DataFrame (not a dictionary)
                    if realtime_df is not None:
                        if '总市值' in realtime_df.columns:
                            # Convert from Yuan to billions
                            self.market_value = realtime_df['总市值'].iloc[0] / 1_000_000_000
                        elif 'market_value' in realtime_df.columns:
                            self.market_value = realtime_df['market_value'].iloc[0] / 1_000_000_000
            except Exception as e:
                self.logger.warning(f"Failed to fetch realtime market value: {e}")
        
        # Calculate daily fluctuation (high-low range as percentage)
        if 'high' in self.data.columns and 'low' in self.data.columns:
            self.data['price_swing'] = (self.data['high'] - self.data['low']) / self.data['low']
        
        # Calculate volume ratio (current volume / 5-day average volume)
        if 'volume' in self.data.columns:
            self.data['volume_ma5'] = self.data['volume'].rolling(window=5).mean()
            self.data['volume_ratio'] = self.data['volume'] / self.data['volume_ma5']
        
        # Calculate moving averages for price
        if 'close' in self.data.columns:
            self.data['ma5'] = self.data['close'].rolling(window=5).mean()
            self.data['ma10'] = self.data['close'].rolling(window=10).mean()
            self.data['ma20'] = self.data['close'].rolling(window=20).mean()
            self.data['ma30'] = self.data['close'].rolling(window=30).mean()
    
    def _check_price_swing(self) -> Tuple[bool, str]:
        """
        Step 1: Check if the stock's price swing is within the desired range (3-5%).
        
        Returns:
            Tuple[bool, str]: Result and description
        """
        if 'price_swing' not in self.data.columns:
            return False, "Price swing data not available"
        
        # Get the latest price swing
        latest_swing = self.data['price_swing'].iloc[-1] * 100  # convert to percentage
        
        # Check if it's within our target range
        is_valid = self.swing_min * 100 <= latest_swing <= self.swing_max * 100
        
        if is_valid:
            description = f"Price swing {latest_swing:.2f}% is within target range ({self.swing_min*100:.0f}%-{self.swing_max*100:.0f}%)"
        else:
            if latest_swing < self.swing_min * 100:
                description = f"Price swing {latest_swing:.2f}% is too low (below {self.swing_min*100:.0f}%)"
            else:
                description = f"Price swing {latest_swing:.2f}% is too high (above {self.swing_max*100:.0f}%)"
        
        return is_valid, description
    
    def _check_volume_ratio(self) -> Tuple[bool, str]:
        """
        Step 2: Check volume ratio (current volume / average volume).
        Eliminate stocks with volume ratio < 1.
        
        Returns:
            Tuple[bool, str]: Result and description
        """
        if 'volume_ratio' not in self.data.columns:
            return False, "Volume ratio data not available"
        
        # Get the latest volume ratio
        latest_ratio = self.data['volume_ratio'].iloc[-1]
        
        # Check if volume ratio is >= 1
        is_valid = latest_ratio >= 1.0
        
        if is_valid:
            description = f"Volume ratio {latest_ratio:.2f} is sufficient (>= 1.0)"
        else:
            description = f"Volume ratio {latest_ratio:.2f} is too low (< 1.0)"
        
        return is_valid, description
    
    def _check_turnover_rate(self) -> Tuple[bool, str]:
        """
        Step 3: Check turnover rate.
        Eliminate stocks with turnover < 5% or > 10%.
        
        Returns:
            Tuple[bool, str]: Result and description
        """
        # First try to use the turnover_rate column if available
        if 'turnover_rate' in self.data.columns:
            # Get the latest turnover rate value
            # The 换手率 column is in percentage form (e.g., 5.2 means 5.2%)
            latest_turnover = self.data['turnover_rate'].iloc[-1]
            
            # Convert from percentage to decimal (e.g., 5.2% to 0.052)
            # This is necessary since our thresholds (turnover_min and turnover_max) are in decimal form
            latest_turnover = latest_turnover / 100
                
            turnover_rate = latest_turnover
        # Fall back to calculation method if turnover_rate column is not available
        elif self.market_value is not None and 'amount' in self.data.columns:
            # Calculate approximate turnover rate using trading amount and market value
            latest_amount = self.data['amount'].iloc[-1] / 100000000  # convert to billions
            turnover_rate = latest_amount / self.market_value
        else:
            return True, "Turnover rate check skipped (insufficient data)"
        
        # Check if turnover rate is within desired range
        is_valid = self.turnover_min <= turnover_rate <= self.turnover_max
        
        if is_valid:
            description = f"Turnover rate {turnover_rate:.2%} is within target range ({self.turnover_min:.0%}-{self.turnover_max:.0%})"
        else:
            if turnover_rate < self.turnover_min:
                description = f"Turnover rate {turnover_rate:.2%} is too low (< {self.turnover_min:.0%})"
            else:
                description = f"Turnover rate {turnover_rate:.2%} is too high (> {self.turnover_max:.0%})"
        
        return is_valid, description
    
    def _check_market_value(self) -> Tuple[bool, str]:
        """
        Step 4: Check market value.
        Eliminate stocks with market value < 50B or > 200B.
        
        Returns:
            Tuple[bool, str]: Result and description
        """
        # If market_value is None, try to get it from the data
        if self.market_value is None and 'market_value' in self.data.columns:
            # 总市值 is in Yuan, convert to billions
            self.market_value = self.data['market_value'].iloc[-1] / 1_000_000_000
        
        # If we still don't have a market value, return skip message
        if self.market_value is None:
            return True, "Market value check skipped (value not provided)"
        
        # market_value is now in billions (converted from Yuan if from '总市值' column)
        # Check if market value is within desired range
        is_valid = self.market_value_min <= self.market_value <= self.market_value_max
        
        if is_valid:
            description = f"Market value {self.market_value:.2f}B is within target range ({self.market_value_min}B-{self.market_value_max}B)"
        else:
            if self.market_value < self.market_value_min:
                description = f"Market value {self.market_value:.2f}B is too small (< {self.market_value_min}B)"
            else:
                description = f"Market value {self.market_value:.2f}B is too large (> {self.market_value_max}B)"
        
        return is_valid, description
    
    def _check_trading_volume(self) -> Tuple[bool, str]:
        """
        Step 5: Check trading volume pattern.
        Look for increasing volume or volume with clear pattern.
        
        Returns:
            Tuple[bool, str]: Result and description
        """
        if 'volume' not in self.data.columns:
            return False, "Volume data not available"
        
        # Get recent volume data (last 5 days)
        recent_volume = self.data['volume'].iloc[-5:].values
        
        # Check if volume is trending up
        is_increasing = recent_volume[-1] > recent_volume[0]
        
        # Check volume pattern (not strictly monotonic but generally increasing)
        # Count how many days volume increased compared to previous day
        increases = sum(1 for i in range(1, len(recent_volume)) if recent_volume[i] > recent_volume[i-1])
        has_good_pattern = increases >= 3  # At least 3 out of 4 days had increasing volume
        
        is_valid = is_increasing or has_good_pattern
        
        if is_valid:
            if is_increasing:
                description = "Recent volume is trending upward"
            else:
                description = "Volume shows a favorable pattern"
        else:
            description = "Volume pattern is unfavorable"
        
        return is_valid, description
    
    def _check_k_line_pattern(self) -> Tuple[bool, str]:
        """
        Step 6: Check K-line pattern.
        Look for upward scattered pattern with increasing trend.
        
        Returns:
            Tuple[bool, str]: Result and description
        """
        if not all(col in self.data.columns for col in ['open', 'close', 'high', 'low']):
            return False, "K-line data not available"
        
        # Get recent data (last 5 days)
        recent_data = self.data.iloc[-5:]
        
        # Check if price is in an uptrend
        is_uptrend = recent_data['close'].iloc[-1] > recent_data['close'].iloc[0]
        
        # Check for strong bullish candles in recent days
        bullish_days = sum(1 for i in range(len(recent_data)) 
                          if recent_data['close'].iloc[i] > recent_data['open'].iloc[i])
        
        # Check if K-line doesn't have strong pressure from above
        last_candle = recent_data.iloc[-1]
        has_upper_space = last_candle['high'] > last_candle['close'] and \
                          (last_candle['high'] - last_candle['close']) / last_candle['close'] < 0.01
        
        is_valid = is_uptrend and bullish_days >= 3 and has_upper_space
        
        if is_valid:
            description = "K-line shows favorable upward pattern with minimal overhead pressure"
        else:
            if not is_uptrend:
                description = "K-line lacks upward trend"
            elif bullish_days < 3:
                description = "Insufficient bullish candles"
            else:
                description = "K-line shows significant overhead pressure"
        
        return is_valid, description
    
    def _check_hourly_chart(self) -> Tuple[bool, str]:
        """
        Step 7: Check hourly chart.
        Look for strength in hourly charts with strong buying at close.
        
        Returns:
            Tuple[bool, str]: Result and description
        """
        # This step requires intraday data which isn't typically available
        # in the daily dataset we're working with.
        # We'll provide a placeholder implementation that can be enhanced
        # if intraday data becomes available.
        
        # For now, we'll use the most recent daily data as a proxy
        if 'close' not in self.data.columns or 'open' not in self.data.columns:
            return True, "Hourly chart check skipped (intraday data not available)"
        
        # Get the latest daily candle
        latest = self.data.iloc[-1]
        
        # Check if closing price is higher than opening price (bullish)
        is_bullish = latest['close'] > latest['open']
        
        # Check if closing price is near the day's high (strong end-of-day buying)
        close_to_high = (latest['high'] - latest['close']) / latest['high'] < 0.005
        
        is_valid = is_bullish and close_to_high
        
        if is_valid:
            description = "Daily close shows strength (proxy for favorable hourly chart)"
        else:
            description = "Daily close lacks strength (intraday pattern may be unfavorable)"
        
        return is_valid, description
    
    def _check_moving_average(self) -> Tuple[bool, str]:
        """
        Step 8: Check moving average line.
        Look for stocks breaking above MA around 14:30.
        
        Returns:
            Tuple[bool, str]: Result and description
        """
        if not all(col in self.data.columns for col in ['close', 'ma20']):
            return False, "Moving average data not available"
        
        # Get latest price and MA20
        latest_close = self.data['close'].iloc[-1]
        latest_ma20 = self.data['ma20'].iloc[-1]
        
        # Check if price is above MA20
        is_above_ma = latest_close > latest_ma20
        
        # Check if price was below MA20 in recent days and crossed above
        recent_data = self.data.iloc[-5:]
        recent_crossover = (recent_data['close'] < recent_data['ma20']).any() and \
                           recent_data['close'].iloc[-1] > recent_data['ma20'].iloc[-1]
        
        is_valid = is_above_ma
        
        if is_valid and recent_crossover:
            description = "Price recently crossed above MA20 (very favorable)"
        elif is_valid:
            description = "Price is above MA20"
        else:
            description = "Price is below MA20"
        
        return is_valid, description
    
    def apply_strategy(self) -> StrategyResult:
        """
        Apply the Overnight Holding Strategy to the data and return a standardized result.
        
        Returns:
            StrategyResult: Standardized result with signal and metadata
        """
        # Check if we have enough data
        if self.data is None or len(self.data) < 20:  # Need at least 20 days for proper analysis
            return StrategyResult(
                signal="Hold",
                description="Insufficient data for analysis",
                confidence=0.0
            )
        
        # Run all checks and store results
        self.criteria_results = {
            "price_swing": self._check_price_swing(),
            "volume_ratio": self._check_volume_ratio(),
            "turnover_rate": self._check_turnover_rate(),
            "market_value": self._check_market_value(),
            "trading_volume": self._check_trading_volume(),
            "k_line_pattern": self._check_k_line_pattern(),
            "hourly_chart": self._check_hourly_chart(),
            "moving_average": self._check_moving_average()
        }
        
        # Count how many criteria pass
        passing_criteria = sum(1 for result, _ in self.criteria_results.values() if result)
        total_criteria = len(self.criteria_results)
        
        # Key criteria that must pass for a buy signal
        essential_criteria = ["price_swing", "volume_ratio", "k_line_pattern", "moving_average"]
        essential_pass = all(self.criteria_results[criteria][0] for criteria in essential_criteria)
        
        # Generate signal based on criteria
        if essential_pass and passing_criteria >= total_criteria - 1:
            signal = "Buy"
            strength = 0.8
            confidence = 0.9
            description = f"Strong overnight holding candidate ({passing_criteria}/{total_criteria} criteria met)"
        elif essential_pass and passing_criteria >= total_criteria - 2:
            signal = "Buy"
            strength = 0.6
            confidence = 0.7
            description = f"Moderate overnight holding candidate ({passing_criteria}/{total_criteria} criteria met)"
        elif passing_criteria >= total_criteria - 3:
            signal = "Hold"
            strength = 0.2
            confidence = 0.5
            description = f"Potential overnight holding candidate ({passing_criteria}/{total_criteria} criteria met)"
        else:
            signal = "Hold"
            strength = 0.0
            confidence = 0.3
            description = f"Weak overnight holding candidate ({passing_criteria}/{total_criteria} criteria met)"
        
        # Add details about each criterion to metadata
        metadata = {}
        for name, (passed, desc) in self.criteria_results.items():
            metadata[name] = {
                "passed": passed,
                "description": desc
            }
        
        # Add overall counts to metadata
        metadata["passing_criteria"] = passing_criteria
        metadata["total_criteria"] = total_criteria
        metadata["essential_pass"] = essential_pass
        
        return StrategyResult(
            signal=signal,
            description=description,
            strength=strength,
            confidence=confidence,
            metadata=metadata
        )
    
    
    def fallback_signal(self) -> StrategyResult:
        """
        Provide a fallback signal when normal signal generation fails.
        
        Returns:
            StrategyResult: Fallback signal based on simpler criteria
        """
        try:
            # Check if we have at least some data to analyze
            if self.data is None or len(self.data) < 5:
                return StrategyResult(
                    signal="Hold",
                    description="Insufficient data for analysis",
                    confidence=0.0
                )
            
            # Get recent price data
            recent_data = self.data.tail(3)
            latest_close = recent_data['close'].iloc[-1]
            
            # Check if price is rising
            price_rising = latest_close > recent_data['close'].iloc[0]
            
            # Check if volume is above average (if volume data is available)
            volume_high = False
            if 'volume' in self.data.columns and 'volume_ma5' in self.data.columns:
                latest_volume = recent_data['volume'].iloc[-1]
                avg_volume = recent_data['volume_ma5'].iloc[-1]
                volume_high = latest_volume > avg_volume
            
            # Simple signal logic based on price trend and volume
            if price_rising and volume_high:
                return StrategyResult(
                    signal="Buy",
                    description="Fallback: Rising price with above-average volume",
                    strength=0.4,
                    confidence=0.6
                )
            elif price_rising:
                return StrategyResult(
                    signal="Hold",
                    description="Fallback: Rising price but normal volume",
                    strength=0.2,
                    confidence=0.5
                )
            else:
                return StrategyResult(
                    signal="Hold",
                    description="Fallback: Price not showing strength",
                    strength=0.0,
                    confidence=0.3
                )
                
        except Exception as e:
            return StrategyResult(
                signal="Hold",
                description=f"Error in fallback analysis: {str(e)[:50]}",
                confidence=0.0
            )
