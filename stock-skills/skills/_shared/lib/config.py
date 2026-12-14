from dataclasses import dataclass

from dataclasses import dataclass
from typing import Optional

@dataclass
class AnalysisConfig:
    min_days: int
    max_days: int
    min_growth: float = 8.0
    start_date: Optional[str] = None
    end_date: Optional[str] = None

class RunConfig:
    def __init__(self, stock_code: str, rate: float, days: Optional[int] = None,
                 start_date: Optional[str] = None, end_date: Optional[str] = None):
        self.stock_code = stock_code
        self.rate = rate
        self.days = days
        self.start_date = start_date
        self.end_date = end_date

    def create_analysis_config(self, days: int) -> AnalysisConfig:
        """Create an AnalysisConfig instance with the specified days."""
        return AnalysisConfig(
            min_days=days,
            max_days=days,
            min_growth=self.rate,
            start_date=self.start_date,
            end_date=self.end_date
        )
