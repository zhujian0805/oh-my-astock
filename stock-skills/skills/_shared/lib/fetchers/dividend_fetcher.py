"""
Dividend Fetcher Module
专门处理股票分红相关数据的获取器

This module provides functionality to fetch dividend-related data including:
- 现金分红-股息率 (Cash Dividend - Dividend Yield)
- 分红配送详情 (Dividend Distribution Details)

Includes caching and error handling mechanisms.
"""

import akshare as ak
import pandas as pd
import logging
from typing import Optional, List, Dict, Any
from .base_fetcher import BaseFetcher
from ..utils.api_utils import retry_on_failure

class DividendFetcher(BaseFetcher):
    """
    Specialized fetcher for dividend-related data with caching support
    专门处理分红数据的获取器，包含缓存支持
    """
    
    def __init__(self, *args, **kwargs):
        super().__init__(*args, **kwargs)
        self.logger = logging.getLogger(__name__)
    
    @retry_on_failure(max_retries=3, delay=2)
    def get_dividend_detail(self, symbol: str, force_refresh: bool = False) -> Optional[pd.DataFrame]:
        """
        获取指定股票的分红配送详情
        Get dividend distribution details for a specific stock with caching
        
        Args:
            symbol: Stock symbol (e.g., "300073")
            force_refresh: Whether to force refresh the cache
            
        Returns:
            DataFrame with dividend details or None if failed
        """
        # Create cache key
        cache_path = self.cache_manager.get_cache_path('dividend_detail', symbol, stock_code=symbol)

        # Try to load from cache first (cache for 24 hours)
        if not force_refresh:
            cached_data = self.cache_manager.load_cache(cache_path, cache_time=86400)  # 24 hours
            if cached_data is not None:
                self.logger.debug(f"从缓存获取股票 {symbol} 的分红详情 / Loading dividend details for {symbol} from cache")
                return cached_data
        
        try:
            self.logger.debug(f"正在获取股票 {symbol} 的分红详情... / Fetching dividend details for stock {symbol}...")
            
            # Get dividend details using akshare
            dividend_df = ak.stock_fhps_detail_em(symbol=symbol)
            
            if dividend_df is not None and not dividend_df.empty:
                # Cache the result
                self.cache_manager.save_cache(cache_path, dividend_df)
                self.logger.debug(f"成功获取股票 {symbol} 的分红数据 / Successfully retrieved dividend data for {symbol}")
                return dividend_df
            else:
                self.logger.warning(f"股票 {symbol} 没有分红数据 / No dividend data found for stock {symbol}")
                return None
                
        except Exception as e:
            self.logger.error(f"获取股票 {symbol} 分红详情失败 / Failed to get dividend details for stock {symbol}: {str(e)}")
            return None
    
    def get_latest_dividend_detail(self, symbol: str, force_refresh: bool = False) -> Optional[pd.DataFrame]:
        """
        获取指定股票的最新分红配送详情 - 处理缺失日期的回退逻辑
        Get latest dividend distribution details for a specific stock - handles missing dates with fallback logic
        
        如果股权登记日或除权除息日缺失，则使用倒数第二条有这些数据的记录
        If 股权登记日 or 除权除息日 is missing, use the second-to-last record that has this data
        
        Args:
            symbol: Stock symbol (e.g., "300073")
            force_refresh: Whether to force refresh the cache
            
        Returns:
            DataFrame with latest dividend details (with fallback logic) or None if failed
        """
        dividend_df = self.get_dividend_detail(symbol, force_refresh)
        
        if dividend_df is None or dividend_df.empty:
            return None
        
        # Check if we have the key date columns
        date_columns = ['股权登记日', '除权除息日']
        available_date_columns = [col for col in date_columns if col in dividend_df.columns]
        
        if not available_date_columns:
            # No date columns found, return latest record as before
            self.logger.debug(f"股票 {symbol} 的分红数据中未找到日期列，返回最新记录 / No date columns found for {symbol}, returning latest record")
            latest_dividend = dividend_df.tail(1)
            return latest_dividend
        
        # Sort by index to ensure we're working with the correct order (newest last)
        dividend_df_sorted = dividend_df.sort_index()
        
        # Try to find the best record with available dates
        selected_record = self._find_best_dividend_record(dividend_df_sorted, available_date_columns, symbol)
        
        if selected_record is not None:
            self.logger.debug(f"成功获取股票 {symbol} 的分红数据 (应用了回退逻辑) / Successfully retrieved dividend data for {symbol} (with fallback logic applied)")
            return selected_record
        else:
            # Fallback to latest record if no suitable record found
            self.logger.warning(f"股票 {symbol} 所有分红记录的关键日期都缺失，返回最新记录 / All dividend records for {symbol} have missing key dates, returning latest record")
            latest_dividend = dividend_df_sorted.tail(1)
            return latest_dividend
    
    def _find_best_dividend_record(self, dividend_df: pd.DataFrame, date_columns: List[str], symbol: str) -> Optional[pd.DataFrame]:
        """
        查找最佳分红记录 - 优先选择有完整日期的最新记录，如果最新记录缺失日期则回退
        Find the best dividend record - prioritize latest record with complete dates, fallback if latest has missing dates
        
        Args:
            dividend_df: Sorted dividend DataFrame (oldest to newest)
            date_columns: List of available date columns to check
            symbol: Stock symbol for logging
            
        Returns:
            DataFrame with single best record or None if no suitable record found
        """
        # Iterate from the newest to oldest records
        for i in range(len(dividend_df) - 1, -1, -1):
            record = dividend_df.iloc[i:i+1].copy()
            
            # Check if this record has valid (non-null, non-empty) dates
            has_valid_dates = True
            for date_col in date_columns:
                date_value = record[date_col].iloc[0]
                
                # Check if date is null, empty, or contains placeholder values
                if (pd.isna(date_value) or 
                    str(date_value).strip() == '' or 
                    str(date_value).strip() in ['-', '--', 'N/A', 'n/a', '待定', '未定', '暂未确定']):
                    has_valid_dates = False
                    break
            
            if has_valid_dates:
                # Found a record with valid dates
                if i == len(dividend_df) - 1:
                    # This is the latest record and it has valid dates
                    self.logger.debug(f"股票 {symbol} 最新分红记录有完整日期信息 / Latest dividend record for {symbol} has complete date information")
                else:
                    # This is not the latest record, we're falling back
                    self.logger.info(f"股票 {symbol} 最新分红记录缺失关键日期，回退到第 {len(dividend_df) - i} 条记录 / "
                                   f"Latest dividend record for {symbol} missing key dates, falling back to record #{len(dividend_df) - i}")
                
                return record
        
        # No record with valid dates found
        self.logger.warning(f"股票 {symbol} 所有分红记录都缺失关键日期信息 / All dividend records for {symbol} are missing key date information")
        return None
    
    def get_dividend_yield(self, symbol: str, force_refresh: bool = False) -> Optional[float]:
        """
        获取指定股票的最新股息率 (现金分红-股息率)
        Get the latest dividend yield (现金分红-股息率) for a specific stock
        
        Args:
            symbol: Stock symbol (e.g., "300073")
            force_refresh: Whether to force refresh the cache
            
        Returns:
            Float value of dividend yield (as decimal, e.g., 0.05 for 5%) or None if not available
        """
        latest_dividend = self.get_latest_dividend_detail(symbol, force_refresh)
        
        if latest_dividend is None or latest_dividend.empty:
            return None
        
        # Look for dividend yield column
        dividend_yield_cols = ['现金分红-股息率', '股息率']
        dividend_yield_col = None
        
        for col in dividend_yield_cols:
            if col in latest_dividend.columns:
                dividend_yield_col = col
                break
        
        if dividend_yield_col is None:
            self.logger.warning(f"股票 {symbol} 的分红数据中未找到股息率列 / Dividend yield column not found for stock {symbol}")
            return None
        
        try:
            dividend_yield = latest_dividend[dividend_yield_col].iloc[0]
            # Convert to numeric, handling NaN values
            dividend_yield = pd.to_numeric(dividend_yield, errors='coerce')
            
            if pd.isna(dividend_yield):
                self.logger.warning(f"股票 {symbol} 的股息率数据无效 / Invalid dividend yield data for stock {symbol}")
                return None
            
            return float(dividend_yield)
            
        except Exception as e:
            self.logger.error(f"解析股票 {symbol} 的股息率失败 / Failed to parse dividend yield for stock {symbol}: {str(e)}")
            return None
    
    def get_stocks_by_dividend_yield(self, symbols: List[str], min_yield: float = 0.0, 
                                   max_yield: float = float('inf'), force_refresh: bool = False) -> Dict[str, float]:
        """
        根据股息率筛选股票
        Filter stocks by dividend yield
        
        Args:
            symbols: List of stock symbols to check
            min_yield: Minimum dividend yield (as decimal, e.g., 0.05 for 5%)
            max_yield: Maximum dividend yield (as decimal, e.g., 0.10 for 10%)
            force_refresh: Whether to force refresh the cache
            
        Returns:
            Dictionary mapping qualifying stock symbols to their dividend yields
        """
        qualifying_stocks = {}
        
        for symbol in symbols:
            try:
                dividend_yield = self.get_dividend_yield(symbol, force_refresh)
                
                if dividend_yield is not None and min_yield <= dividend_yield <= max_yield:
                    qualifying_stocks[symbol] = dividend_yield
                    
            except Exception as e:
                self.logger.error(f"检查股票 {symbol} 的股息率时出错 / Error checking dividend yield for stock {symbol}: {str(e)}")
                continue
        
        self.logger.info(f"从 {len(symbols)} 只股票中筛选出 {len(qualifying_stocks)} 只符合股息率条件的股票 / "
                        f"Filtered {len(qualifying_stocks)} stocks meeting dividend yield criteria from {len(symbols)} stocks")
        
        return qualifying_stocks
    
    def parse_filter_condition(self, filter_str: str) -> tuple:
        """
        解析过滤条件
        Parse filter condition like '>5', '<3', '>=2.5', etc.
        
        Args:
            filter_str: Filter string (e.g., '>5', '<3')
            
        Returns:
            Tuple of (operator, value)
        """
        # Remove spaces
        filter_str = filter_str.strip()
        
        # Parse different operators
        if filter_str.startswith('>='):
            return ('>=', float(filter_str[2:]))
        elif filter_str.startswith('<='):
            return ('<=', float(filter_str[2:]))
        elif filter_str.startswith('>'):
            return ('>', float(filter_str[1:]))
        elif filter_str.startswith('<'):
            return ('<', float(filter_str[1:]))
        elif filter_str.startswith('='):
            return ('=', float(filter_str[1:]))
        else:
            # Try to parse as equals
            try:
                return ('=', float(filter_str))
            except ValueError:
                raise ValueError(f"无效的过滤条件格式: {filter_str} / Invalid filter format: {filter_str}")
    
    def apply_dividend_yield_filter(self, df: pd.DataFrame, filter_condition: str) -> pd.DataFrame:
        """
        应用股息率过滤条件 (股息率以小数形式存储，如0.05表示5%)
        Apply dividend yield filter condition (dividend yield stored as decimal, e.g., 0.05 means 5%)
        
        Args:
            df: DataFrame with dividend details
            filter_condition: Filter condition string (e.g., '>5', '<3' - will be converted to decimal)
            
        Returns:
            Filtered DataFrame
        """
        if df is None or df.empty:
            return df
        
        try:
            operator, value = self.parse_filter_condition(filter_condition)
            
            # Convert percentage value to decimal (e.g., 5% -> 0.05)
            decimal_value = value / 100.0
            
            # Check if dividend yield column exists
            dividend_yield_cols = ['现金分红-股息率', '股息率']
            dividend_yield_col = None
            
            for col in dividend_yield_cols:
                if col in df.columns:
                    dividend_yield_col = col
                    break
            
            if dividend_yield_col is None:
                self.logger.warning(f"DataFrame中未找到股息率列 / Dividend yield column not found in DataFrame")
                return pd.DataFrame()  # Return empty DataFrame
            
            # Convert to numeric, handling NaN values
            df[dividend_yield_col] = pd.to_numeric(df[dividend_yield_col], errors='coerce')
            
            # Apply filter based on operator
            if operator == '>':
                filtered_df = df[df[dividend_yield_col] > decimal_value]
            elif operator == '>=':
                filtered_df = df[df[dividend_yield_col] >= decimal_value]
            elif operator == '<':
                filtered_df = df[df[dividend_yield_col] < decimal_value]
            elif operator == '<=':
                filtered_df = df[df[dividend_yield_col] <= decimal_value]
            elif operator == '=':
                filtered_df = df[df[dividend_yield_col] == decimal_value]
            else:
                self.logger.error(f"不支持的操作符: {operator} / Unsupported operator: {operator}")
                return df
            
            # Remove rows with NaN dividend yield
            filtered_df = filtered_df[filtered_df[dividend_yield_col].notna()]
            
            self.logger.info(f"应用过滤条件 '{filter_condition}' (转换为小数: {decimal_value:.6f}) 后，从 {len(df)} 条记录筛选出 {len(filtered_df)} 条 / "
                           f"After applying filter '{filter_condition}' (converted to decimal: {decimal_value:.6f}), filtered {len(filtered_df)} records from {len(df)}")
            
            return filtered_df
            
        except Exception as e:
            self.logger.error(f"应用股息率过滤失败 / Failed to apply dividend yield filter: {str(e)}")
            return df
