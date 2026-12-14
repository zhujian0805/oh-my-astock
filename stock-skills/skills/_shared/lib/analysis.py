from abc import ABC, abstractmethod
from typing import Dict, List
import pandas as pd
from .config import AnalysisConfig

class AnalysisStrategy(ABC):
    """Abstract base class for analysis strategies"""
    @abstractmethod
    def analyze(self, df: pd.DataFrame, config: AnalysisConfig) -> Dict:
        pass

class ConsecutiveMovementStrategy(AnalysisStrategy):
    """Concrete strategy for consecutive rise/fall analysis"""
    
    def analyze(self, df: pd.DataFrame, config: AnalysisConfig) -> Dict:
        growth_streaks = {days: [] for days in range(config.min_days, config.max_days + 1)}
        
        for stock, data in df.groupby("股票代码"):
            data = data.sort_values("日期").reset_index(drop=True)
            self._analyze_stock(data, growth_streaks, config)

        return growth_streaks

    def _analyze_stock(self, data: pd.DataFrame, growth_streaks: Dict, config: AnalysisConfig):
        growth_rates = data["涨跌幅"].values
        dates = data["日期"]

        for i in range(len(growth_rates) - 1):
            streak = self._check_streak(growth_rates, dates, data, i, config)
            if streak:
                days, dates_list, rows_list, rates = streak
                if days >= config.min_days and days in growth_streaks:
                    growth_streaks[days].append((dates_list, rows_list, rates))

    def _check_streak(self, growth_rates: List, dates: pd.Series, data: pd.DataFrame, start_idx: int, config: AnalysisConfig):
        streak = 0
        current_streak_rates = []
        streak_dates = []
        streak_rows = []

        is_rise = config.min_growth > 0
        threshold = abs(config.min_growth)

        for j in range(config.max_days):
            if start_idx + j + 1 >= len(growth_rates):
                break
            
            current_rate = growth_rates[start_idx + j + 1]
            if self._is_streak_condition_met(current_rate, is_rise, threshold):
                streak += 1
                current_streak_rates.append(current_rate)
                streak_dates.append(dates.iloc[start_idx + j + 1])
                streak_rows.append(data.iloc[start_idx + j + 1])
            else:
                break

        return (streak, streak_dates, streak_rows, current_streak_rates) if streak > 0 else None

    def _is_streak_condition_met(self, current_rate: float, is_rise: bool, threshold: float) -> bool:
        """Check if the current rate meets the streak condition."""
        return (is_rise and current_rate > threshold) or (not is_rise and current_rate < -threshold)
