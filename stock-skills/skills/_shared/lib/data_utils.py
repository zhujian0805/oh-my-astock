"""Utility functions for data normalization and preprocessing."""

import pandas as pd
import numpy as np
from typing import Dict, List

def normalize_column_names(data: pd.DataFrame) -> pd.DataFrame:
    """
    Normalize column names from potentially Chinese to standard English names.
    
    Args:
        data: DataFrame with stock data
        
    Returns:
        DataFrame with normalized column names
    """
    # Create a copy to avoid modifying the original data
    normalized_data = data.copy()
    
    # Map various column names to standardized names
    column_mapping = {
        # Price columns
        '收盘': 'close',
        '收盘价': 'close',
        '开盘': 'open',
        '开盘价': 'open',
        '最高': 'high',
        '最高价': 'high',
        '最低': 'low',
        '最低价': 'low',
        # Volume columns
        '成交量': 'volume',
        '成交额': 'turnover',
        '成交金额': 'turnover',
        # Date columns
        '日期': 'date',
        '时间': 'date',
        # Other columns
        '涨跌幅': 'pct_change',
        '涨跌额': 'change',
        '振幅': 'amplitude',
        '换手率': 'turnover_rate'
    }
    
    # Apply column mapping
    for chinese_name, english_name in column_mapping.items():
        if chinese_name in normalized_data.columns and english_name not in normalized_data.columns:
            normalized_data[english_name] = normalized_data[chinese_name]
    
    # Handle alternative volume column names
    if 'volume' not in normalized_data.columns and 'vol' in normalized_data.columns:
        normalized_data['volume'] = normalized_data['vol']
    
    return normalized_data

def validate_required_columns(data: pd.DataFrame, required_columns: List[str] = None) -> bool:
    """
    Validate that required columns exist in the data.
    
    Args:
        data: DataFrame with stock data
        required_columns: List of required column names
        
    Returns:
        bool: True if all required columns exist, False otherwise
    """
    if required_columns is None:
        required_columns = ['close', 'high', 'low', 'volume']
    
    return all(col in data.columns for col in required_columns)

def normalize_data_types(data: pd.DataFrame) -> pd.DataFrame:
    """
    Normalize data types to prevent mixed type errors.
    
    Args:
        data: DataFrame with stock data
        
    Returns:
        DataFrame with normalized data types
    """
    normalized_data = data.copy()
    
    # Convert date column to datetime if it exists
    date_cols = ['date', 'Date', 'datetime', 'Datetime', 'time', 'Time']
    for col in date_cols:
        if col in normalized_data.columns:
            normalized_data[col] = pd.to_datetime(normalized_data[col], errors='coerce')
            if normalized_data[col].isnull().any():
                print(f"Warning: Some date values could not be parsed in column {col}")
    
    # Convert numeric columns to float
    numeric_cols = ['open', 'high', 'low', 'close', 'volume', 'turnover', 
                   'change', 'pct_change', 'amplitude', 'turnover_rate']
    for col in numeric_cols:
        if col in normalized_data.columns:
            normalized_data[col] = pd.to_numeric(normalized_data[col], errors='coerce')
    
    # Ensure the index is properly set to a date column if exists
    if 'date' in normalized_data.columns and not normalized_data['date'].isnull().all():
        # Set the date as index if it's not already
        if not isinstance(normalized_data.index, pd.DatetimeIndex):
            normalized_data = normalized_data.set_index('date')
    
    return normalized_data