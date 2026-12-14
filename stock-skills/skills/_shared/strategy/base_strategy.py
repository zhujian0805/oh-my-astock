"""Base strategy class with common methods and standardized interface for all strategies."""

import abc
import pandas as pd
from typing import Optional, Dict, Any
import logging

logger = logging.getLogger(__name__)

class StrategyResult:
    """Standardized result object for strategy signals."""
    
    def __init__(self, signal: str, description: str = "", strength: float = 0.0, 
                 confidence: float = 0.0, metadata: Dict[str, Any] = None):
        self.signal = signal
        self.description = description
        self.strength = strength  # -1.0 to 1.0 (negative for sell, positive for buy)
        self.confidence = confidence  # 0.0 to 1.0
        self.metadata = metadata or {}
    
    def __str__(self):
        if self.description:
            return f"{self.signal} | {self.description}"
        return self.signal
    
    def to_dict(self):
        """Convert to dictionary for serialization."""
        return {
            'signal': self.signal,
            'description': self.description,
            'strength': self.strength,
            'confidence': self.confidence,
            'metadata': self.metadata
        }

class BaseStrategy(abc.ABC):
    """Base strategy class with common methods for all strategies."""
    
    def __init__(self, data: pd.DataFrame):
        """Initialize with stock data."""
        self.data = data.copy() if data is not None else None
        self.name = self.__class__.__name__
        self.logger = logging.getLogger(f"{__name__}.{self.name}")
        
    def prepare_data(self):
        """Prepare data for strategy analysis. Override in subclasses if needed."""
        pass
    
    @abc.abstractmethod
    def apply_strategy(self) -> StrategyResult:
        """
        Apply the strategy to the data and return a standardized result.
        
        Returns:
            StrategyResult: Standardized result object with signal and metadata
        """
        pass
    
    def analyze(self) -> StrategyResult:
        """
        Main analysis method that handles data preparation and strategy application.
        
        Returns:
            StrategyResult: Standardized result object with signal and metadata
        """
        try:
            # Prepare data if needed
            self.prepare_data()
            
            # Apply the strategy
            result = self.apply_strategy()
            
            # Validate result
            if not isinstance(result, StrategyResult):
                raise TypeError(f"Strategy {self.name} must return a StrategyResult object")
            
            return result
            
        except Exception as e:
            self.logger.error(f"Error in {self.name}: {str(e)}", exc_info=True)
            return self.fallback_signal()
    
    def fallback_signal(self) -> StrategyResult:
        """
        Generate a default fallback signal when the main strategy fails.
        
        Returns:
            StrategyResult: Fallback signal
        """
        try:
            if self.data is None or len(self.data) < 5:
                return StrategyResult(
                    signal="Hold",
                    description="Insufficient data for analysis",
                    confidence=0.0
                )
            
            # Generic price movement logic that works for most strategies
            recent_data = self.data.tail(5)
            if 'close' not in recent_data.columns:
                return StrategyResult(
                    signal="Hold",
                    description="No close price data available",
                    confidence=0.0
                )
                
            last_price = recent_data['close'].iloc[-1]
            avg_price = recent_data['close'].mean()
            
            if last_price > avg_price * 1.05:  # Price is 5% above 5-day average
                return StrategyResult(
                    signal="Sell",
                    description="Fallback: price above average",
                    strength=-0.3,
                    confidence=0.5
                )
            elif last_price < avg_price * 0.95:  # Price is 5% below 5-day average
                return StrategyResult(
                    signal="Buy",
                    description="Fallback: price below average",
                    strength=0.3,
                    confidence=0.5
                )
            else:
                return StrategyResult(
                    signal="Hold",
                    description="Fallback: price near average",
                    strength=0.0,
                    confidence=0.3
                )
        except Exception as e:
            self.logger.error(f"Fallback signal error in {self.name}: {str(e)}")
            return StrategyResult(
                signal="Hold",
                description=f"Fallback error: {str(e)}",
                confidence=0.0
            )
    
    def validate_data(self, required_columns: list = None, min_periods: int = 10) -> bool:
        """
        Validate that data meets requirements for strategy analysis.
        
        Args:
            required_columns: List of required column names
            min_periods: Minimum number of data points required
            
        Returns:
            bool: True if data is valid, False otherwise
        """
        if self.data is None:
            return False
            
        if len(self.data) < min_periods:
            return False
            
        if required_columns:
            return all(col in self.data.columns for col in required_columns)
            
        return True