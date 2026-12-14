from dataclasses import dataclass
import pandas as pd

@dataclass
class StockData:
    """Data class to hold stock information"""
    code: str
    date: pd.Timestamp
    open_price: float
    close_price: float
    high: float
    low: float
    change_pct: float
    change_amount: float
    amplitude: float
    volume: float
    amount: float
    turnover: float
