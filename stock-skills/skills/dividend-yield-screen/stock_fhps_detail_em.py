#!/usr/bin/env python3
import os as _os, sys as _sys
_sys.path.insert(0, _os.path.join(_os.path.dirname(_os.path.abspath(__file__)), "..", "_shared"))
"""
分红配送详情查询工具
Dividend Distribution Detail Query Tool

使用东方财富网分红配送详情API获取股票分红信息，并支持按股息率过滤
Uses East Money dividend distribution detail API to get stock dividend information with filtering by dividend yield

=== 重构改进 / Refactoring Improvements ===
1. 使用lib目录中的StockFetcher获取股票代码，提高代码重用性
   Uses StockFetcher from lib directory for getting stock codes, improving code reusability
   
2. 集成lib目录中的DividendFetcher获取分红数据，包含缓存功能
   Integrates DividendFetcher from lib directory for dividend data with caching functionality
   
3. 只检查最新/最近的分红记录，提高效率
   Only checks the latest/most recent dividend record for efficiency
   
4. 集成现有的缓存和错误处理机制
   Integrates existing caching and error handling mechanisms
"""

import akshare as ak
import pandas as pd
import argparse
import sys
import time
from typing import List, Optional
import re
import logging
import concurrent.futures
from concurrent.futures import ThreadPoolExecutor, as_completed
import threading
from datetime import datetime, timedelta

# Import from lib directory for stock code fetching
from lib.stock_fetcher import StockFetcher
from lib.fetchers.metadata_fetcher import MetadataFetcher  # Add import for getting stock names

# Configure logging
logging.basicConfig(level=logging.INFO, format='%(asctime)s - %(levelname)s - %(message)s')
logger = logging.getLogger(__name__)


class StockDividendAnalyzer:
    """股票分红分析器 / Stock Dividend Analyzer"""
    
    def __init__(self, debug: bool = False, max_workers: int = 5):
        """
        初始化分红分析器
        
        Args:
            debug: Whether to enable debug mode
            max_workers: Maximum number of parallel workers for processing stocks
        """
        self.debug = debug
        self.max_workers = max_workers
        if debug:
            logger.setLevel(logging.DEBUG)
        
        # Initialize StockFetcher for getting stock codes
        self.stock_fetcher = StockFetcher()
        
        # Initialize MetadataFetcher for getting stock names (reuse StockFetcher's initialized one)
        self.metadata_fetcher = self.stock_fetcher.metadata_fetcher
        
        # Thread lock for progress tracking
        self.progress_lock = threading.Lock()
    
    def get_all_stock_codes(self) -> List[str]:
        """
        获取所有股票代码 - 使用lib目录中的现有功能
        Get all stock codes using existing lib functionality
        
        Returns:
            List of stock codes
        """
        try:
            logger.info("正在获取所有股票代码... / Fetching all stock codes...")
            stock_codes = self.stock_fetcher.get_all_stock_codes()
            logger.info(f"成功获取 {len(stock_codes)} 个股票代码 / Successfully retrieved {len(stock_codes)} stock codes")
            
            if self.debug:
                logger.debug(f"前10个股票代码 / First 10 stock codes: {stock_codes[:10]}")
            
            return stock_codes
            
        except Exception as e:
            logger.error(f"获取股票代码失败 / Failed to fetch stock codes: {str(e)}")
            # Fallback method using akshare directly
            try:
                logger.info("尝试备用方法... / Trying fallback method...")
                stock_df = ak.stock_zh_a_spot_em()
                stock_codes = stock_df['代码'].tolist()
                logger.info(f"备用方法成功获取 {len(stock_codes)} 个股票代码 / Fallback method retrieved {len(stock_codes)} stock codes")
                return stock_codes
            except Exception as fallback_e:
                logger.error(f"备用方法也失败 / Fallback method also failed: {str(fallback_e)}")
                return []
    
    def get_dividend_detail(self, symbol: str) -> Optional[pd.DataFrame]:
        """
        获取指定股票的分红配送详情 - 使用lib中的缓存功能
        Get dividend distribution details for a specific stock - using cached functionality from lib
        
        Args:
            symbol: Stock symbol (e.g., "300073")
            
        Returns:
            DataFrame with latest dividend details or None if failed
        """
        # Use the cached dividend fetcher from lib
        return self.stock_fetcher.get_latest_dividend_detail(symbol)
    
    def apply_dividend_yield_filter(self, df: pd.DataFrame, filter_condition: str) -> pd.DataFrame:
        """
        应用股息率过滤条件 - 使用lib中的功能
        Apply dividend yield filter condition using lib functionality
        
        Args:
            df: DataFrame with dividend details
            filter_condition: Filter condition string (e.g., '>5', '<3')
            
        Returns:
            Filtered DataFrame
        """
        # Use the dividend filter from lib
        return self.stock_fetcher.apply_dividend_yield_filter(df, filter_condition)
    
    def get_stock_name(self, symbol: str) -> str:
        """
        获取股票名称
        Get stock name
        
        Args:
            symbol: Stock symbol
            
        Returns:
            Stock name
        """
        try:
            return self.metadata_fetcher.get_stock_name(symbol)
        except Exception as e:
            logger.warning(f"获取股票 {symbol} 名称失败 / Failed to get name for stock {symbol}: {str(e)}")
            return f"Unknown-{symbol}"

    def analyze_single_stock(self, symbol: str, dividend_yield_filter: Optional[str] = None,
                            period_filter: Optional[str] = None, upcoming_days: Optional[int] = None) -> Optional[pd.DataFrame]:
        """
        分析单只股票的最新分红情况
        Analyze latest dividend situation for a single stock

        Args:
            symbol: Stock symbol
            dividend_yield_filter: Optional dividend yield filter (e.g., '>5')
            period_filter: Optional reporting period regex filter (e.g., '2025')
            upcoming_days: Optional filter for upcoming dividends within N days

        Returns:
            Filtered latest dividend DataFrame or None
        """
        logger.info(f"开始分析股票 {symbol} 的最新分红情况... / Starting latest dividend analysis for stock {symbol}...")

        # Get latest dividend details
        dividend_df = self.get_dividend_detail(symbol)

        if dividend_df is None or dividend_df.empty:
            logger.warning(f"股票 {symbol} 无分红数据 / No dividend data for stock {symbol}")
            return None

        # Apply reporting period filter if provided
        if period_filter:
            dividend_df = self.apply_reporting_period_filter(dividend_df, period_filter)

        # Apply upcoming dividend filter if provided
        if upcoming_days is not None:
            dividend_df = self.apply_upcoming_dividend_filter(dividend_df, upcoming_days)

        # Apply dividend yield filter if provided
        if dividend_yield_filter:
            dividend_df = self.apply_dividend_yield_filter(dividend_df, dividend_yield_filter)

        if dividend_df.empty:
            logger.info(f"股票 {symbol} 的最新分红记录不符合过滤条件 / Latest dividend record for stock {symbol} doesn't match filter criteria")
            return None

        return dividend_df
    
    def _process_single_stock(self, symbol: str, dividend_yield_filter: Optional[str] = None,
                             period_filter: Optional[str] = None, upcoming_days: Optional[int] = None) -> tuple:
        """
        处理单只股票的分红分析 (线程安全)
        Process dividend analysis for a single stock (thread-safe)

        Args:
            symbol: Stock symbol
            dividend_yield_filter: Optional dividend yield filter
            period_filter: Optional reporting period regex filter
            upcoming_days: Optional filter for upcoming dividends within N days

        Returns:
            Tuple of (symbol, result_dataframe, success)
        """
        try:
            # Add small delay to avoid overwhelming the API in parallel mode
            time.sleep(0.05)

            result = self.analyze_single_stock(symbol, dividend_yield_filter, period_filter, upcoming_days)
            if result is not None and not result.empty:
                # Add stock symbol and name to the result
                result = result.copy()
                result['股票代码'] = symbol
                result['股票名称'] = self.get_stock_name(symbol)
                return (symbol, result, True)
            else:
                return (symbol, None, False)
        except Exception as e:
            logger.error(f"处理股票 {symbol} 时出错 / Error processing stock {symbol}: {str(e)}")
            return (symbol, None, False)

    def analyze_multiple_stocks_parallel(self, symbols: List[str], dividend_yield_filter: Optional[str] = None,
                                       period_filter: Optional[str] = None, upcoming_days: Optional[int] = None, max_stocks: int = 50) -> pd.DataFrame:
        """
        并行分析多只股票的最新分红情况
        Analyze latest dividend situation for multiple stocks in parallel

        Args:
            symbols: List of stock symbols
            dividend_yield_filter: Optional dividend yield filter
            period_filter: Optional reporting period regex filter
            upcoming_days: Optional filter for upcoming dividends within N days
            max_stocks: Maximum number of stocks to process

        Returns:
            Combined DataFrame with all qualifying latest dividend records
        """
        symbols_to_process = symbols[:max_stocks]
        logger.info(f"开始并行分析 {len(symbols_to_process)} 只股票的最新分红情况 (最多 {self.max_workers} 个并发线程)... / Starting parallel latest dividend analysis for {len(symbols_to_process)} stocks (max {self.max_workers} concurrent threads)...")

        all_results = []
        processed_count = 0
        successful_count = 0

        # Use ThreadPoolExecutor for parallel processing
        with ThreadPoolExecutor(max_workers=self.max_workers) as executor:
            # Submit all tasks
            future_to_symbol = {
                executor.submit(self._process_single_stock, symbol, dividend_yield_filter, period_filter, upcoming_days): symbol
                for symbol in symbols_to_process
            }

            # Process completed tasks
            for future in as_completed(future_to_symbol):
                symbol = future_to_symbol[future]
                try:
                    symbol_result, result_df, success = future.result()

                    with self.progress_lock:
                        processed_count += 1

                        if success and result_df is not None:
                            all_results.append(result_df)
                            successful_count += 1

                        # Progress indicator
                        if processed_count % 10 == 0 or processed_count == len(symbols_to_process):
                            logger.info(f"已处理 {processed_count}/{len(symbols_to_process)} 只股票 (成功: {successful_count}) / Processed {processed_count}/{len(symbols_to_process)} stocks (successful: {successful_count})")

                except Exception as e:
                    with self.progress_lock:
                        processed_count += 1
                        logger.error(f"处理股票 {symbol} 的future时出错 / Error processing future for stock {symbol}: {str(e)}")

        if all_results:
            combined_df = pd.concat(all_results, ignore_index=True)
            logger.info(f"并行分析完成，共找到 {len(combined_df)} 条符合条件的最新分红记录 / Parallel analysis complete, found {len(combined_df)} qualifying latest dividend records")
            return combined_df
        else:
            logger.warning("未找到符合条件的最新分红记录 / No qualifying latest dividend records found")
            return pd.DataFrame()

    def analyze_multiple_stocks(self, symbols: List[str], dividend_yield_filter: Optional[str] = None,
                              period_filter: Optional[str] = None, upcoming_days: Optional[int] = None, max_stocks: int = 50, use_parallel: bool = True) -> pd.DataFrame:
        """
        分析多只股票的最新分红情况 (支持并行和串行模式)
        Analyze latest dividend situation for multiple stocks (supports parallel and serial modes)

        Args:
            symbols: List of stock symbols
            dividend_yield_filter: Optional dividend yield filter
            period_filter: Optional reporting period regex filter
            upcoming_days: Optional filter for upcoming dividends within N days
            max_stocks: Maximum number of stocks to process
            use_parallel: Whether to use parallel processing (default: True)

        Returns:
            Combined DataFrame with all qualifying latest dividend records
        """
        if use_parallel and len(symbols) > 1:
            return self.analyze_multiple_stocks_parallel(symbols, dividend_yield_filter, period_filter, upcoming_days, max_stocks)
        else:
            return self.analyze_multiple_stocks_serial(symbols, dividend_yield_filter, period_filter, upcoming_days, max_stocks)
    
    def analyze_multiple_stocks_serial(self, symbols: List[str], dividend_yield_filter: Optional[str] = None,
                                     period_filter: Optional[str] = None, upcoming_days: Optional[int] = None, max_stocks: int = 50) -> pd.DataFrame:
        """
        串行分析多只股票的最新分红情况 (原始方法)
        Analyze latest dividend situation for multiple stocks serially (original method)

        Args:
            symbols: List of stock symbols
            dividend_yield_filter: Optional dividend yield filter
            period_filter: Optional reporting period regex filter
            upcoming_days: Optional filter for upcoming dividends within N days
            max_stocks: Maximum number of stocks to process

        Returns:
            Combined DataFrame with all qualifying latest dividend records
        """
        logger.info(f"开始串行分析 {min(len(symbols), max_stocks)} 只股票的最新分红情况... / Starting serial latest dividend analysis for {min(len(symbols), max_stocks)} stocks...")

        all_results = []
        processed_count = 0

        for symbol in symbols[:max_stocks]:
            try:
                result = self.analyze_single_stock(symbol, dividend_yield_filter, period_filter, upcoming_days)
                if result is not None and not result.empty:
                    # Add stock symbol and name to the result
                    result = result.copy()
                    result['股票代码'] = symbol
                    result['股票名称'] = self.get_stock_name(symbol)
                    all_results.append(result)

                processed_count += 1

                # Progress indicator
                if processed_count % 10 == 0:
                    logger.info(f"已处理 {processed_count}/{min(len(symbols), max_stocks)} 只股票 / Processed {processed_count}/{min(len(symbols), max_stocks)} stocks")

                # Rate limiting to avoid overwhelming the API in serial mode
                time.sleep(0.1)

            except Exception as e:
                logger.error(f"处理股票 {symbol} 时出错 / Error processing stock {symbol}: {str(e)}")
                continue

        if all_results:
            combined_df = pd.concat(all_results, ignore_index=True)
            logger.info(f"串行分析完成，共找到 {len(combined_df)} 条符合条件的最新分红记录 / Serial analysis complete, found {len(combined_df)} qualifying latest dividend records")
            return combined_df
        else:
            logger.warning("未找到符合条件的最新分红记录 / No qualifying latest dividend records found")
            return pd.DataFrame()
    
    def display_results(self, df: pd.DataFrame, max_rows: int = 20, sort_by_upcoming: bool = False):
        """
        显示分析结果 (按股息率降序排列，股息率显示为百分比)
        Display analysis results (sorted by dividend yield in descending order, dividend yield shown as percentage)

        Args:
            df: Results DataFrame
            max_rows: Maximum number of rows to display
            sort_by_upcoming: Whether to sort by upcoming date instead of dividend yield
        """
        if df is None or df.empty:
            print("无结果显示 / No results to display")
            return

        # Sort by upcoming date if requested, otherwise by dividend yield
        if sort_by_upcoming and '距离天数' in df.columns:
            df = self.sort_by_upcoming_date(df)
        else:
            df = self.sort_by_dividend_yield(df)

        # Format dividend yield as percentage for display
        df = self.format_dividend_yield_as_percentage(df)

        print(f"\n{'='*80}")
        if sort_by_upcoming:
            print(f"即将分红股票分析结果 (按日期排序) / Upcoming Dividend Analysis Results (Sorted by Date)")
        else:
            print(f"最新分红配送详情分析结果 (按股息率降序排列) / Latest Dividend Distribution Analysis Results (Sorted by Dividend Yield DESC)")
        print(f"{'='*80}")
        print(f"总记录数 / Total Records: {len(df)}")

        if len(df) > max_rows:
            if sort_by_upcoming:
                print(f"显示前 {max_rows} 条记录 (按日期) / Showing top {max_rows} records (by date)")
            else:
                print(f"显示前 {max_rows} 条记录 (按股息率降序) / Showing top {max_rows} records (by dividend yield DESC)")
            display_df = df.head(max_rows)
        else:
            display_df = df

        # Select key columns for display (use percentage formatted column)
        base_columns = ['股票代码', '股票名称', '报告期', '股息率(%)', '现金分红-现金分红比例',
                      '每股收益', '每股净资产', '股权登记日', '除权除息日', '方案进度']

        # Add '距离天数' column if present (for upcoming dividend filter)
        if '距离天数' in display_df.columns:
            key_columns = ['股票代码', '股票名称', '距离天数', '报告期', '股息率(%)', '现金分红-现金分红比例',
                          '股权登记日', '除权除息日', '方案进度']
        else:
            key_columns = base_columns

        # Debug: Print available columns
        if self.debug:
            logger.debug(f"Available columns in DataFrame: {df.columns.tolist()}")

        # Only include columns that exist in the DataFrame
        display_columns = [col for col in key_columns if col in display_df.columns]

        # Use the better formatted pretty table output from output_formatter
        from lib.output_formatter import display_table

        if display_columns:
            # Convert DataFrame to list of rows for display_table
            rows = display_df[display_columns].values.tolist()
            headers = display_columns
            display_table(rows, headers, title="股票分红详情 / Stock Dividend Details")
        else:
            # Fallback to all columns if key columns not found
            rows = display_df.values.tolist()
            headers = display_df.columns.tolist()
            display_table(rows, headers, title="股票分红详情 / Stock Dividend Details")

        # Summary statistics (using original decimal values)
        if '现金分红-股息率' in df.columns:
            dividend_yield_series = pd.to_numeric(df['现金分红-股息率'], errors='coerce')
            dividend_yield_series = dividend_yield_series.dropna()

            if not dividend_yield_series.empty:
                print(f"\n{'='*50}")
                print("股息率统计 / Dividend Yield Statistics:")
                print(f"平均值 / Average: {dividend_yield_series.mean() * 100:.2f}%")
                print(f"中位数 / Median: {dividend_yield_series.median() * 100:.2f}%")
                print(f"最大值 / Maximum: {dividend_yield_series.max() * 100:.2f}%")
                print(f"最小值 / Minimum: {dividend_yield_series.min() * 100:.2f}%")
    
    def sort_by_dividend_yield(self, df: pd.DataFrame) -> pd.DataFrame:
        """
        按股息率降序排列结果
        Sort results by dividend yield in descending order
        
        Args:
            df: Results DataFrame
            
        Returns:
            Sorted DataFrame
        """
        if df is None or df.empty:
            return df
        
        dividend_yield_col = '现金分红-股息率'
        if dividend_yield_col not in df.columns:
            logger.warning(f"DataFrame中未找到股息率列 '{dividend_yield_col}' / Dividend yield column '{dividend_yield_col}' not found in DataFrame")
            return df
        
        # Convert to numeric, handling NaN values
        df = df.copy()
        df[dividend_yield_col] = pd.to_numeric(df[dividend_yield_col], errors='coerce')
        
        # Sort by dividend yield in descending order, with NaN values at the bottom
        sorted_df = df.sort_values(by=dividend_yield_col, ascending=False, na_position='last')
        
        logger.info(f"结果已按股息率降序排列 / Results sorted by dividend yield in descending order")
        return sorted_df

    def match_stocks_by_regex(self, all_stocks: List[str], regex_patterns: List[str]) -> List[str]:
        """
        使用正则表达式匹配股票代码
        Match stock codes using regex patterns
        
        Args:
            all_stocks: List of all available stock codes
            regex_patterns: List of regex patterns to match against
            
        Returns:
            List of matched stock codes
        """
        import re
        
        matched_stocks = set()
        
        for pattern in regex_patterns:
            try:
                # Try to compile the regex pattern
                compiled_pattern = re.compile(pattern)
                pattern_matches = [stock for stock in all_stocks if compiled_pattern.match(stock)]
                matched_stocks.update(pattern_matches)
                
                logger.info(f"正则表达式 '{pattern}' 匹配到 {len(pattern_matches)} 只股票 / Regex '{pattern}' matched {len(pattern_matches)} stocks")
                
                if self.debug and pattern_matches:
                    logger.debug(f"匹配结果 / Matched stocks: {pattern_matches[:10]}{'...' if len(pattern_matches) > 10 else ''}")
                    
            except re.error as e:
                logger.error(f"无效的正则表达式 '{pattern}': {str(e)} / Invalid regex '{pattern}': {str(e)}")
                # Treat as literal string if regex compilation fails
                literal_matches = [stock for stock in all_stocks if pattern in stock]
                matched_stocks.update(literal_matches)
                logger.info(f"作为字面字符串匹配到 {len(literal_matches)} 只股票 / Matched {len(literal_matches)} stocks as literal string")
        
        result = list(matched_stocks)
        logger.info(f"总共匹配到 {len(result)} 只唯一股票 / Total matched {len(result)} unique stocks")
        
        return result

    def parse_stock_input(self, stock_input: str) -> List[str]:
        """
        解析股票输入，支持直接代码和正则表达式
        Parse stock input, supporting direct codes and regex patterns
        
        Args:
            stock_input: Comma-separated stock codes or regex patterns
            
        Returns:
            List of stock codes (expanded from regex if applicable)
        """
        # Split by comma and clean up
        input_patterns = [pattern.strip() for pattern in stock_input.split(',') if pattern.strip()]
        
        # Check if any pattern looks like regex (contains special regex characters)
        regex_chars = set('^$.*+?{}[]|()\\')
        has_regex = any(any(char in pattern for char in regex_chars) for pattern in input_patterns)
        
        if not has_regex:
            # All patterns look like literal stock codes
            logger.info(f"解析为直接股票代码: {input_patterns} / Parsed as direct stock codes: {input_patterns}")
            return input_patterns
        else:
            # At least one pattern contains regex characters, get all stocks and match
            logger.info(f"检测到正则表达式模式，获取所有股票代码进行匹配... / Detected regex patterns, fetching all stock codes for matching...")
            all_stocks = self.get_all_stock_codes()
            
            if not all_stocks:
                logger.error("无法获取所有股票代码用于正则匹配 / Failed to get all stock codes for regex matching")
                return []
            
            matched_stocks = self.match_stocks_by_regex(all_stocks, input_patterns)
            return matched_stocks

    def format_dividend_yield_as_percentage(self, df: pd.DataFrame) -> pd.DataFrame:
        """
        将股息率从小数格式转换为百分比格式显示
        Convert dividend yield from decimal format to percentage format for display
        
        Args:
            df: DataFrame with dividend details
            
        Returns:
            DataFrame with formatted dividend yield
        """
        if df is None or df.empty:
            return df
        
        dividend_yield_col = '现金分红-股息率'
        if dividend_yield_col not in df.columns:
            return df
        
        df = df.copy()
        
        # Convert to numeric first
        df[dividend_yield_col] = pd.to_numeric(df[dividend_yield_col], errors='coerce')
        
        # Create a new column for display (keep original for calculations)
        df['股息率(%)'] = df[dividend_yield_col].apply(
            lambda x: f"{x * 100:.2f}%" if pd.notna(x) else "N/A"
        )
        
        return df

    def apply_reporting_period_filter(self, df: pd.DataFrame, period_regex: str) -> pd.DataFrame:
        """
        应用报告期正则表达式过滤条件
        Apply reporting period regex filter condition

        Args:
            df: DataFrame with dividend details
            period_regex: Regular expression pattern to match reporting period (e.g., '2025')

        Returns:
            Filtered DataFrame
        """
        if df is None or df.empty:
            return df

        try:
            # Check if reporting period column exists
            period_col = '报告期'
            if period_col not in df.columns:
                logger.warning(f"DataFrame中未找到报告期列 / Reporting period column not found in DataFrame")
                return df

            # Convert to string to ensure regex matching works
            df[period_col] = df[period_col].astype(str)

            # Apply regex filter
            filtered_df = df[df[period_col].str.contains(period_regex, regex=True, na=False)]

            logger.info(f"应用报告期过滤条件 '{period_regex}' 后，从 {len(df)} 条记录筛选出 {len(filtered_df)} 条 / "
                       f"After applying reporting period filter '{period_regex}', filtered {len(filtered_df)} records from {len(df)}")

            return filtered_df

        except Exception as e:
            logger.error(f"应用报告期过滤失败 / Failed to apply reporting period filter: {str(e)}")
            return df

    def apply_upcoming_dividend_filter(self, df: pd.DataFrame, days: int) -> pd.DataFrame:
        """
        过滤即将分红的股票（根据股权登记日或除权除息日）
        Filter stocks with upcoming dividend dates (based on registration date or ex-dividend date)

        Args:
            df: DataFrame with dividend details
            days: Number of days to look ahead

        Returns:
            Filtered DataFrame with 'Days Until' column added
        """
        if df is None or df.empty:
            return df

        try:
            registration_col = '股权登记日'
            ex_dividend_col = '除权除息日'

            # Make a copy to avoid modifying original
            df = df.copy()

            today = datetime.now().date()
            future_date = today + timedelta(days=days)

            logger.info(f"筛选从 {today} 到 {future_date} ({days}天内) 的分红股票 / "
                       f"Filtering dividend stocks from {today} to {future_date} (within {days} days)")

            # Parse dates and filter
            def parse_date(date_str):
                """Parse date string, return None if invalid"""
                if pd.isna(date_str) or str(date_str).strip() in ['', '-', 'nan']:
                    return None
                try:
                    return pd.to_datetime(str(date_str)).date()
                except:
                    return None

            # Parse registration date
            if registration_col in df.columns:
                df['parsed_registration_date'] = df[registration_col].apply(parse_date)
            else:
                df['parsed_registration_date'] = None

            # Parse ex-dividend date
            if ex_dividend_col in df.columns:
                df['parsed_ex_dividend_date'] = df[ex_dividend_col].apply(parse_date)
            else:
                df['parsed_ex_dividend_date'] = None

            # Filter: either registration date or ex-dividend date is within the range
            def is_upcoming(row):
                reg_date = row.get('parsed_registration_date')
                ex_date = row.get('parsed_ex_dividend_date')

                # Check registration date
                if reg_date and today <= reg_date <= future_date:
                    return True

                # Check ex-dividend date
                if ex_date and today <= ex_date <= future_date:
                    return True

                return False

            filtered_df = df[df.apply(is_upcoming, axis=1)].copy()

            # Add "Days Until" column showing days until the nearest upcoming date
            def calculate_days_until(row):
                reg_date = row.get('parsed_registration_date')
                ex_date = row.get('parsed_ex_dividend_date')

                upcoming_dates = []
                if reg_date and today <= reg_date <= future_date:
                    upcoming_dates.append(reg_date)
                if ex_date and today <= ex_date <= future_date:
                    upcoming_dates.append(ex_date)

                if upcoming_dates:
                    nearest_date = min(upcoming_dates)
                    days_until = (nearest_date - today).days
                    return days_until
                return None

            filtered_df['距离天数'] = filtered_df.apply(calculate_days_until, axis=1)

            # Drop the temporary parsed date columns
            filtered_df = filtered_df.drop(columns=['parsed_registration_date', 'parsed_ex_dividend_date'])

            logger.info(f"应用即将分红过滤后，从 {len(df)} 条记录筛选出 {len(filtered_df)} 条 / "
                       f"After applying upcoming dividend filter, filtered {len(filtered_df)} records from {len(df)}")

            return filtered_df

        except Exception as e:
            logger.error(f"应用即将分红过滤失败 / Failed to apply upcoming dividend filter: {str(e)}")
            return df

    def sort_by_upcoming_date(self, df: pd.DataFrame) -> pd.DataFrame:
        """
        按即将到来的分红日期排序（最近的在前）
        Sort by upcoming dividend date (nearest first)

        Args:
            df: DataFrame with dividend details and '距离天数' column

        Returns:
            Sorted DataFrame
        """
        if df is None or df.empty:
            return df

        days_until_col = '距离天数'
        if days_until_col not in df.columns:
            logger.warning(f"DataFrame中未找到 '{days_until_col}' 列 / '{days_until_col}' column not found in DataFrame")
            return df

        # Sort by days until (ascending - nearest first)
        sorted_df = df.sort_values(by=days_until_col, ascending=True, na_position='last')

        logger.info(f"结果已按即将分红日期排序 / Results sorted by upcoming dividend date")
        return sorted_df
def main():
    """主函数 / Main function"""
    parser = argparse.ArgumentParser(
        description='股票分红配送详情分析工具 / Stock Dividend Distribution Analysis Tool',
        formatter_class=argparse.RawDescriptionHelpFormatter,
        epilog="""
示例用法 / Usage Examples:
  %(prog)s -s 300073                    # 查询单只股票的最新分红详情
  %(prog)s -s 300073 -f '>5'           # 查询股息率大于5%%%%的最新分红记录
  %(prog)s -s 300073 -p '2025'         # 查询报告期包含2025的分红记录
  %(prog)s -s 300073 -f '>5' -p '2024|2025'  # 查询股息率大于5%%%%且报告期包含2024或2025的记录
  %(prog)s -s 300073,000001 -f '<2'    # 查询多只股票股息率小于2%%%%的最新记录
  %(prog)s -s '^60.*' -f '>3' -m 50    # 查询所有60开头股票中股息率大于3%%%%的记录
  %(prog)s -s '^30[0-9]{{4}}$' -f '>5'   # 查询所有创业板股票(30开头6位数)股息率大于5%%%%的记录
  %(prog)s -s '^60.*,^00.*' -f '>2'    # 查询所有沪市主板和深市主板股票股息率大于2%%%%的记录
  %(prog)s -a -f '>3' -m 20            # 查询所有股票中股息率大于3%%%%的最新记录（最多20只股票）
  %(prog)s -a -f '>2' -p '2025' -m 50 -w 10  # 使用10个并发线程分析50只股票，过滤2025年报告期
  %(prog)s -a -f '>3' --no-parallel    # 禁用并行处理，使用串行模式
  %(prog)s -a -u 30 -m 50              # 查询未来30天内即将分红的股票（最多50只）
  %(prog)s -s '^60.*' -u 60 -f '>3'    # 查询沪市主板未来60天内分红且股息率大于3%%%%的股票
        """)
    
    parser.add_argument('-s', '--stocks', type=str,
                       help='股票代码或正则表达式，用逗号分隔 / Stock codes or regex patterns separated by commas')
    
    parser.add_argument('-a', '--all', action='store_true',
                       help='分析所有股票 / Analyze all stocks')
    
    parser.add_argument('-f', '--filter', type=str,
                       help='股息率过滤条件(以百分比输入) / Dividend yield filter condition in percentage')
    
    parser.add_argument('-p', '--period-filter', type=str,
                       help='报告期正则表达式过滤条件(如"2025"匹配包含2025的报告期) / Reporting period regex filter (e.g., "2025" to match periods containing 2025)')

    parser.add_argument('-u', '--upcoming', type=int,
                       help='过滤未来N天内即将分红的股票 / Filter stocks with upcoming dividend within N days')

    parser.add_argument('-m', '--max-stocks', type=int, default=50,
                       help='处理的最大股票数量（默认50） / Maximum number of stocks to process (default: 50)')
    
    parser.add_argument('-r', '--max-rows', type=int, default=20,
                       help='显示的最大行数（默认20） / Maximum number of rows to display (default: 20)')
    
    parser.add_argument('-o', '--output', type=str,
                       help='输出文件路径（CSV格式） / Output file path (CSV format)')
    
    parser.add_argument('-d', '--debug', action='store_true',
                       help='启用调试模式 / Enable debug mode')
    
    parser.add_argument('-w', '--workers', type=int, default=5,
                       help='并行处理的最大线程数（默认5） / Maximum number of parallel worker threads (default: 5)')
    
    parser.add_argument('--no-parallel', action='store_true',
                       help='禁用并行处理，使用串行模式 / Disable parallel processing, use serial mode')
    
    args = parser.parse_args()
    
    # Validate arguments
    if not args.stocks and not args.all:
        parser.error("必须指定 -s/--stocks 或 -a/--all / Must specify either -s/--stocks or -a/--all")
    
    if args.stocks and args.all:
        parser.error("不能同时指定 -s/--stocks 和 -a/--all / Cannot specify both -s/--stocks and -a/--all")
    
    # Validate workers count
    if args.workers < 1:
        parser.error("线程数必须至少为1 / Workers count must be at least 1")
    elif args.workers > 20:
        logger.warning("线程数过多可能导致API限制，建议不超过20 / Too many workers may cause API limits, recommend no more than 20")
    
    # Initialize analyzer
    analyzer = StockDividendAnalyzer(debug=args.debug, max_workers=args.workers)
    
    try:
        # Determine which stocks to analyze
        if args.all:
            logger.info("获取所有股票代码... / Getting all stock codes...")
            stock_codes = analyzer.get_all_stock_codes()
            if not stock_codes:
                logger.error("无法获取股票代码 / Failed to get stock codes")
                sys.exit(1)
        else:
            # Parse stock codes from command line (supports regex)
            logger.info("解析股票代码输入... / Parsing stock code input...")
            stock_codes = analyzer.parse_stock_input(args.stocks)
            if not stock_codes:
                logger.error("未提供有效的股票代码或正则表达式未匹配到任何股票 / No valid stock codes provided or regex patterns matched no stocks")
                sys.exit(1)
        
        logger.info(f"将分析 {len(stock_codes)} 只股票 / Will analyze {len(stock_codes)} stocks")
        
        # Analyze stocks
        if len(stock_codes) == 1:
            # Single stock analysis
            result_df = analyzer.analyze_single_stock(stock_codes[0], args.filter, args.period_filter, args.upcoming)
            if result_df is not None:
                result_df = result_df.copy()
                result_df['股票代码'] = stock_codes[0]
                result_df['股票名称'] = analyzer.get_stock_name(stock_codes[0])
        else:
            # Multiple stocks analysis - use parallel processing based on command line argument
            use_parallel = not args.no_parallel
            result_df = analyzer.analyze_multiple_stocks(stock_codes, args.filter, args.period_filter, args.upcoming, args.max_stocks, use_parallel)

        # Display results
        if result_df is not None and not result_df.empty:
            # Determine sorting method based on upcoming filter
            sort_by_upcoming = args.upcoming is not None

            if sort_by_upcoming and '距离天数' in result_df.columns:
                # Sort by upcoming date
                sorted_result_df = analyzer.sort_by_upcoming_date(result_df)
                sort_info = "按即将分红日期排序 / sorted by upcoming dividend date"
            else:
                # Sort results by dividend yield
                sorted_result_df = analyzer.sort_by_dividend_yield(result_df)
                sort_info = "按股息率降序排列 / sorted by dividend yield DESC"

            # Format for display (adds percentage column)
            display_df = analyzer.format_dividend_yield_as_percentage(sorted_result_df)
            analyzer.display_results(display_df, args.max_rows, sort_by_upcoming)

            # Save to file if requested (include both original and formatted columns)
            if args.output:
                try:
                    display_df.to_csv(args.output, index=False, encoding='utf-8-sig')
                    logger.info(f"结果已保存到 {args.output} ({sort_info}，包含百分比格式) / Results saved to {args.output} ({sort_info}, with percentage format)")
                except Exception as e:
                    logger.error(f"保存文件失败 / Failed to save file: {str(e)}")
        else:
            print("未找到符合条件的最新分红记录 / No latest dividend records found matching the criteria")
    
    except KeyboardInterrupt:
        logger.info("用户中断操作 / User interrupted operation")
        sys.exit(1)
    except Exception as e:
        logger.error(f"程序执行出错 / Program execution error: {str(e)}")
        sys.exit(1)


if __name__ == "__main__":
    main()
