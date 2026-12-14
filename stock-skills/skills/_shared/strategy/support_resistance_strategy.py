from strategy.base_strategy import BaseStrategy, StrategyResult
import pandas as pd
import numpy as np
from typing import List, Dict, Tuple, Optional
from lib.data_utils import normalize_column_names

class SupportResistanceStrategy(BaseStrategy):
    """
    Support and Resistance Level Strategy.
    
    This strategy identifies key price levels where a stock has historically reversed direction:
    - Support levels: Price levels where downward trends tend to stop and reverse
    - Resistance levels: Price levels where upward trends tend to face selling pressure
    
    Trading signals are generated based on:
    - Buy when price approaches a strong support level and shows signs of bouncing
    - Sell when price approaches a strong resistance level and shows signs of rejection
    - Hold when price is not near any significant support or resistance level
    """
    
    def __init__(self, data: pd.DataFrame, window_size: int = 10, 
                 strength_threshold: int = 2, proximity_pct: float = 2.0,
                 cluster_threshold: float = 1.0):
        """
        Initialize the Support and Resistance strategy.
        
        Args:
            data: DataFrame with OHLC price data
            window_size: Size of the window for detecting local minima/maxima
            strength_threshold: Minimum number of touches to consider level significant
            proximity_pct: Percentage distance to consider price "near" a level
            cluster_threshold: Percentage for clustering nearby levels together
        """
        # Normalize column names first
        normalized_data = normalize_column_names(data) if data is not None else None
        super().__init__(normalized_data)
        self.window_size = window_size
        self.strength_threshold = strength_threshold
        self.proximity_pct = proximity_pct / 100.0  # Convert to decimal
        self.cluster_threshold = cluster_threshold / 100.0  # Convert to decimal
        self.support_levels = []
        self.resistance_levels = []
        self.support_pivots = []
        self.resistance_pivots = []
        self.clustered_supports = []
        self.clustered_resistances = []
        
        # Ensure required columns exist and are lowercase
        if self.data is not None:
            if 'close' not in self.data.columns and '收盘' in self.data.columns:
                self.data['close'] = self.data['收盘']
            if 'high' not in self.data.columns and '最高' in self.data.columns:
                self.data['high'] = self.data['最高']
            if 'low' not in self.data.columns and '最低' in self.data.columns:
                self.data['low'] = self.data['最低']
                
            # Calculate levels if we have sufficient data
            if len(self.data) > self.window_size * 3:
                self._identify_levels()
                self._cluster_levels()
    
    def _identify_levels(self):
        """Identify support and resistance levels from local minima and maxima."""
        high_series = self.data['high'].values
        low_series = self.data['low'].values
        
        # Find local minima (supports)
        for i in range(self.window_size, len(self.data) - self.window_size):
            if self._is_local_minimum(low_series, i):
                self.support_levels.append(low_series[i])
                self.support_pivots.append((i, low_series[i]))
                
        # Find local maxima (resistances)
        for i in range(self.window_size, len(self.data) - self.window_size):
            if self._is_local_maximum(high_series, i):
                self.resistance_levels.append(high_series[i])
                self.resistance_pivots.append((i, high_series[i]))
    
    def _is_local_minimum(self, series: np.ndarray, idx: int) -> bool:
        """Check if the value at idx is a local minimum."""
        window_left = series[idx-self.window_size:idx]
        window_right = series[idx+1:idx+self.window_size+1]
        
        # Check if current value is less than or equal to all values in the window
        return (series[idx] <= window_left.min() and 
                series[idx] <= window_right.min())
    
    def _is_local_maximum(self, series: np.ndarray, idx: int) -> bool:
        """Check if the value at idx is a local maximum."""
        window_left = series[idx-self.window_size:idx]
        window_right = series[idx+1:idx+self.window_size+1]
        
        # Check if current value is greater than or equal to all values in the window
        return (series[idx] >= window_left.max() and 
                series[idx] >= window_right.max())
                
    def _cluster_levels(self):
        """
        Group nearby support/resistance levels into clusters and count their strength.
        Levels within cluster_threshold% of each other are grouped together.
        """
        # Cluster support levels
        self.clustered_supports = self._cluster_price_levels(self.support_levels)
        
        # Cluster resistance levels
        self.clustered_resistances = self._cluster_price_levels(self.resistance_levels)
        
        # Sort by price level
        self.clustered_supports.sort()
        self.clustered_resistances.sort()
    
    def price_zones(self, levels: List[float]) -> List[List[float]]:
        """
        Group nearby price levels and return a list of (price, strength) tuples.
        
        Args:
            levels: List of price levels to cluster
            
        Returns:
            Member prices of each significant cluster, sorted low to high.
        """
        if not levels:
            return []
            
        # Sort levels
        sorted_levels = sorted(levels)
        
        # Initialize clusters
        clusters = []
        current_cluster = [sorted_levels[0]]
        
        # Cluster similar price levels
        for level in sorted_levels[1:]:
            # Calculate relative difference
            relative_diff = abs(level - current_cluster[0]) / current_cluster[0]
            
            # If close enough, add to current cluster
            if relative_diff <= self.cluster_threshold:
                current_cluster.append(level)
            # Otherwise, finish current cluster and start a new one
            else:
                clusters.append(current_cluster)
                current_cluster = [level]
        
        # Add the last cluster
        if current_cluster:
            clusters.append(current_cluster)
        
        # Only keep significant clusters (strength >= threshold)
        return [cluster for cluster in clusters if len(cluster) >= self.strength_threshold]

    def _cluster_price_levels(self, levels: List[float]) -> List[Tuple[float, int]]:
        return [(sum(group) / len(group), len(group)) for group in self.price_zones(levels)]
    
    def _is_price_near_level(self, price: float, level: float) -> bool:
        """Check if price is within proximity_pct% of the level."""
        return abs(price - level) / level <= self.proximity_pct
    
    def _get_nearest_levels(self, price: float) -> Dict[str, List[Tuple[float, int, float]]]:
        """
        Find nearest support and resistance levels to the current price.
        
        Returns:
            Dict with 'supports' and 'resistances' keys, each containing:
            List of tuples (price_level, strength, distance_percentage)
        """
        nearest = {'supports': [], 'resistances': []}
        
        # Check supports
        for level, strength in self.clustered_supports:
            if self._is_price_near_level(price, level):
                distance_pct = (price - level) / level * 100
                nearest['supports'].append((level, strength, distance_pct))
        
        # Check resistances
        for level, strength in self.clustered_resistances:
            if self._is_price_near_level(price, level):
                distance_pct = (level - price) / price * 100
                nearest['resistances'].append((level, strength, distance_pct))
        
        # Sort by distance (closest first)
        nearest['supports'].sort(key=lambda x: abs(x[2]))
        nearest['resistances'].sort(key=lambda x: abs(x[2]))
        
        return nearest
    
    def apply_strategy(self) -> StrategyResult:
        """
        Apply the Support and Resistance strategy to the data and return a standardized result.
        
        Returns:
            StrategyResult: Standardized result with signal and metadata
        """
        # Check if we have enough data
        if self.data is None or len(self.data) < self.window_size * 3:
            return StrategyResult(
                signal="Hold",
                description="Insufficient data for support/resistance analysis",
                confidence=0.0
            )
        
        # Ensure we've calculated support and resistance levels
        if not self.clustered_supports and not self.clustered_resistances:
            self._identify_levels()
            self._cluster_levels()
        
        # Get latest price
        latest_price = self.data['close'].iloc[-1]
        prev_close = self.data['close'].iloc[-2] if len(self.data) > 1 else latest_price
        
        # Get price movement
        price_change = (latest_price - prev_close) / prev_close
        
        # Find nearest levels
        nearest_levels = self._get_nearest_levels(latest_price)
        
        # Prepare metadata
        metadata = {
            'latest_price': float(latest_price),
            'price_change': float(price_change),
            'supports_count': len(self.clustered_supports),
            'resistances_count': len(self.clustered_resistances)
        }
        
        # Check for trading signals
        
        # 1. Strong Buy: Price bounced UP from a strong support level
        if nearest_levels['supports'] and price_change > 0:
            nearest_support = nearest_levels['supports'][0]
            level, strength, distance = nearest_support
            
            # If we're seeing a bounce (positive change after approaching support)
            if distance > -self.proximity_pct * 100 and distance < 0.5:  # Price is just above support now
                metadata.update({
                    'support_level': float(level),
                    'support_strength': int(strength),
                    'distance_to_support': float(distance)
                })
                return StrategyResult(
                    signal="Buy",
                    description=f"Bounce from strong support at {level:.2f} (strength: {strength})",
                    strength=0.8,
                    confidence=0.9,
                    metadata=metadata
                )
        
        # 2. Strong Sell: Price rejected DOWN from a strong resistance level
        if nearest_levels['resistances'] and price_change < 0:
            nearest_resistance = nearest_levels['resistances'][0]
            level, strength, distance = nearest_resistance
            
            # If we're seeing a rejection (negative change after approaching resistance)
            if distance > -0.5 and distance < self.proximity_pct * 100:  # Price is just below resistance now
                metadata.update({
                    'resistance_level': float(level),
                    'resistance_strength': int(strength),
                    'distance_to_resistance': float(distance)
                })
                return StrategyResult(
                    signal="Sell",
                    description=f"Rejection from resistance at {level:.2f} (strength: {strength})",
                    strength=-0.8,
                    confidence=0.9,
                    metadata=metadata
                )
        
        # 3. Buy: Approaching a strong support level
        if nearest_levels['supports']:
            nearest_support = nearest_levels['supports'][0]
            level, strength, distance = nearest_support
            
            # If we're very close to support but not yet bouncing
            if -1.0 < distance < 0 and strength >= self.strength_threshold + 1:
                metadata.update({
                    'support_level': float(level),
                    'support_strength': int(strength),
                    'distance_to_support': float(distance)
                })
                return StrategyResult(
                    signal="Buy",
                    description=f"Approaching strong support at {level:.2f} (strength: {strength})",
                    strength=0.6,
                    confidence=0.7,
                    metadata=metadata
                )
        
        # 4. Sell: Approaching a strong resistance level
        if nearest_levels['resistances']:
            nearest_resistance = nearest_levels['resistances'][0]
            level, strength, distance = nearest_resistance
            
            # If we're very close to resistance but not yet rejecting
            if 0 < distance < 1.0 and strength >= self.strength_threshold + 1:
                metadata.update({
                    'resistance_level': float(level),
                    'resistance_strength': int(strength),
                    'distance_to_resistance': float(distance)
                })
                return StrategyResult(
                    signal="Sell",
                    description=f"Approaching strong resistance at {level:.2f} (strength: {strength})",
                    strength=-0.6,
                    confidence=0.7,
                    metadata=metadata
                )
        
        # 5. Neutral signal: Between levels or no significant levels nearby
        signal = "Hold"
        strength = 0.0
        confidence = 0.5
        
        # Give more context about nearby levels for the Hold signal
        if nearest_levels['supports'] and nearest_levels['resistances']:
            support_level = nearest_levels['supports'][0][0]
            resistance_level = nearest_levels['resistances'][0][0]
            description = f"Price between support ({support_level:.2f}) and resistance ({resistance_level:.2f})"
            metadata.update({
                'support_level': float(support_level),
                'resistance_level': float(resistance_level)
            })
        elif nearest_levels['supports']:
            support_level = nearest_levels['supports'][0][0]
            description = f"Support nearby at {support_level:.2f}"
            metadata.update({
                'support_level': float(support_level)
            })
        elif nearest_levels['resistances']:
            resistance_level = nearest_levels['resistances'][0][0]
            description = f"Resistance nearby at {resistance_level:.2f}"
            metadata.update({
                'resistance_level': float(resistance_level)
            })
        else:
            description = "No significant support/resistance levels nearby"
            confidence = 0.3
            
        return StrategyResult(
            signal=signal,
            description=description,
            strength=strength,
            confidence=confidence,
            metadata=metadata
        )
    
    def get_support_resistance_levels(self) -> Dict[str, List[Tuple[float, int]]]:
        """
        Get the identified support and resistance levels.
        
        Returns:
            Dict with 'support' and 'resistance' keys, each containing:
            List of tuples (price_level, strength)
        """
        return {
            'support': self.clustered_supports,
            'resistance': self.clustered_resistances
        }
    
    def fallback_signal(self) -> StrategyResult:
        """
        Provide a fallback signal when normal signal generation fails.
        
        Returns:
            StrategyResult: Fallback signal based on simple moving average
        """
        try:
            # Use a simple moving average crossover as fallback
            if self.data is not None and len(self.data) >= 50 and 'close' in self.data.columns:
                self.data['ma20'] = self.data['close'].rolling(window=20).mean()
                self.data['ma50'] = self.data['close'].rolling(window=50).mean()
                
                latest = self.data.iloc[-1]
                
                if latest['close'] > latest['ma20'] > latest['ma50']:
                    return StrategyResult(
                        signal="Buy",
                        description="Fallback: price above moving averages",
                        strength=0.4,
                        confidence=0.6,
                        metadata={
                            'close': float(latest['close']),
                            'ma20': float(latest['ma20']),
                            'ma50': float(latest['ma50'])
                        }
                    )
                elif latest['close'] < latest['ma20'] < latest['ma50']:
                    return StrategyResult(
                        signal="Sell",
                        description="Fallback: price below moving averages",
                        strength=-0.4,
                        confidence=0.6,
                        metadata={
                            'close': float(latest['close']),
                            'ma20': float(latest['ma20']),
                            'ma50': float(latest['ma50'])
                        }
                    )
                
            # If not enough data for MA or no clear signal
            return StrategyResult(
                signal="Hold",
                description="Fallback: insufficient data for analysis",
                confidence=0.0
            )
        except Exception as e:
            return StrategyResult(
                signal="Hold",
                description=f"Fallback error: {str(e)}",
                confidence=0.0
            )
