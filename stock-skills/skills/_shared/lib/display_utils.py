import shutil
from typing import List
import pandas as pd

# Add color constants
GREEN = '\033[92m'
RED = '\033[91m'
RESET = '\033[0m'
BOLD = '\033[1m'

def format_trend_arrow(change: float) -> str:
    """Format a single trend arrow with color based on price change."""
    if change > 0:
        return f"{RED}↑{RESET}"
    elif change < 0:
        return f"{GREEN}↓{RESET}"
    return "-"

def format_trend_triangle(up_count: int, down_count: int) -> str:
    """Format a trend triangle based on up/down counts."""
    if up_count > down_count:
        return f"{RED}▲{RESET}"
    elif down_count > up_count:
        return f"{GREEN}▼{RESET}"
    return "●"

def display_price_trend(df: pd.DataFrame, days: int = None, weekly: bool = False, full_trend: bool = False) -> str:
    """
    Display price trend using colored arrows or triangles.
    
    Args:
        df: DataFrame with price data (must have '收盘' column).
        days: Number of days to display (default: all available data).
        weekly: If True, show weekly aggregated trends.
        full_trend: Deprecated, kept for backward compatibility.
    
    Returns:
        A formatted string representing the price trend.
    """
    if df is None or df.empty or len(df) < 2:
        return "Insufficient data"

    # Check for required columns
    required_columns = ['收盘']
    for col in required_columns:
        if col not in df.columns:
            raise ValueError(f"Missing required column: {col}")

    # Calculate daily changes
    changes = df['收盘'].pct_change().fillna(0).values
    if days:
        changes = changes[-days:]

    trend = []
    # Weekly aggregation only when explicitly requested
    if weekly and len(changes) > 30:
        # Weekly aggregated trends
        week_size = 5
        for i in range(0, len(changes), week_size):
            week_data = changes[i:i+week_size]
            up_count = sum(1 for x in week_data if x > 0)
            down_count = sum(1 for x in week_data if x < 0)
            trend.append(format_trend_triangle(up_count, down_count))
    else:
        # Daily trends (default)
        trend = [format_trend_arrow(chg) for chg in changes]

    trend_str = ''.join(trend)
    term_width = shutil.get_terminal_size().columns
    visible_length = min(len(trend), term_width)
    separator = "-" * visible_length
    
    period = f"{len(changes)} days"
    if weekly and len(changes) > 30:
        period = f"{len(trend)} weeks"

    return f" ({period})\n{separator}\n{trend_str}\n{separator}"
