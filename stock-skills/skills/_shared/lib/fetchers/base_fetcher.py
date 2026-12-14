import pandas as pd
from typing import Optional, Dict, Any, List
import logging
from ..cache.cache_manager import CacheManager
from ..utils.api_utils import retry_on_failure

class BaseFetcher:
    """Base class for all data fetchers with common functionality"""
    
    def __init__(self, cache_manager: Optional[CacheManager] = None,
                 retries: int = 5, delay: int = 5):
        """
        Initialize the base fetcher
        
        Args:
            cache_manager: CacheManager instance for handling caching
            retries: Maximum number of retry attempts
            delay: Delay between retries in seconds
        """
        self.max_retries = retries
        self.retry_delay = delay
        self.cache_manager = cache_manager or CacheManager()
        
    def _normalize_column_names(self, data: pd.DataFrame) -> pd.DataFrame:
        """
        Normalize column names from potentially Chinese to standard English names.
        
        Args:
            data: DataFrame with column names to normalize
            
        Returns:
            DataFrame with normalized column names
        """
        column_mapping = {}
        if '收盘' in data.columns:
            column_mapping['收盘'] = 'close'
        elif '收盘价' in data.columns:
            column_mapping['收盘价'] = 'close'
        if '开盘' in data.columns:
            column_mapping['开盘'] = 'open'
        elif '开盘价' in data.columns:
            column_mapping['开盘价'] = 'open'
        if '最高' in data.columns:
            column_mapping['最高'] = 'high'
        elif '最高价' in data.columns:
            column_mapping['最高价'] = 'high'
        if '最低' in data.columns:
            column_mapping['最低'] = 'low'
        elif '最低价' in data.columns:
            column_mapping['最低价'] = 'low'
        if '日期' in data.columns:
            column_mapping['日期'] = 'date'
        elif '时间' in data.columns:
            column_mapping['时间'] = 'date'
        if column_mapping:
            data = data.rename(columns=column_mapping)
        return data
    
    def _calculate_price_metrics(self, df: pd.DataFrame) -> pd.DataFrame:
        """
        Ensure 涨跌额 / 涨跌幅 / 振幅 are present by deriving them from
        开盘, 收盘, 最高, 最低 (in-place).
        
        Args:
            df: DataFrame to calculate metrics for
            
        Returns:
            DataFrame with calculated metrics
        """
        # Ensure numeric dtype for price columns
        for col in ['开盘', '收盘', '最高', '最低']:
            if col in df.columns:
                df[col] = pd.to_numeric(df[col], errors='coerce')

        # 涨跌额 = 收盘 - 开盘
        if '涨跌额' not in df.columns and {'开盘', '收盘'}.issubset(df.columns):
            df['涨跌额'] = df['收盘'] - df['开盘']

        # 涨跌幅 = 涨跌额 / 开盘 * 100
        if '涨跌幅' not in df.columns and {'涨跌额', '开盘'}.issubset(df.columns):
            df['涨跌幅'] = df['涨跌额'] / df['开盘'] * 100

        # 振幅 = (最高 - 最低) / 收盘 * 100
        if '振幅' not in df.columns and {'最高', '最低', '收盘'}.issubset(df.columns):
            df['振幅'] = (df['最高'] - df['最低']) / df['收盘'] * 100

        return df
