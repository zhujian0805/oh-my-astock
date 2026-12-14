import logging
import pandas as pd
from typing import List, Dict, Any, Tuple, Optional
from lib.stock_fetcher import StockFetcher
import os

class StockDataProvider:
    """Class responsible for fetching and preprocessing stock data."""
    
    def __init__(self, force_refresh=False, warm_cache=False, max_workers=None, logger=None, max_data_age=3):
        self.stock_fetcher = StockFetcher()
        self.force_refresh = force_refresh
        self.warm_cache = warm_cache
        self.max_workers = max_workers
        self.logger = logger or logging.getLogger(__name__)
        self.max_data_age = max_data_age  # New parameter for maximum data age in days
        
    def warm_stock_cache(self, symbols: List[str]) -> Dict[str, bool]:
        """
        Pre-fetch and cache data for a list of symbols.
        
        Args:
            symbols: List of stock symbols to warm cache for
            
        Returns:
            Dictionary with symbols as keys and success status as values
        """
        if not symbols:
            self.logger.warning("No symbols provided for cache warming")
            print("No symbols provided for cache warming")
            return {}
            
        self.logger.info(f"Warming cache for {len(symbols)} symbols...")
        print(f"Warming cache for {len(symbols)} symbols...")
        return self.stock_fetcher.warm_cache(symbols, max_workers=self.max_workers)
    
    def get_all_stock_codes(self) -> List[str]:
        """Retrieve all available stock codes."""
        try:
            all_symbols = self.stock_fetcher.get_all_stock_codes(force_refresh=self.force_refresh)
            if not all_symbols:
                raise Exception("No stock codes returned")
            return all_symbols
        except Exception as e:
            self.logger.error(f"Error fetching stock codes: {str(e)}")
            print(f"Error fetching stock codes: {str(e)}")
            # Fallback to a default list if fetcher doesn't support getting all symbols
            return ['600938', '000001', '601398', '601939']
    
    def validate_stock_data(self, data: pd.DataFrame) -> bool:
        """
        Validate if stock data is recent enough (contains data for the last N trading days).
        
        Args:
            data: DataFrame with stock data, must have a date column or date index
            
        Returns:
            bool: True if data is valid, False otherwise
        """
        if data is None or data.empty or len(data) < 30:
            return False
        
        # Check if data has a DatetimeIndex
        if isinstance(data.index, pd.DatetimeIndex):
            # Data already has date as index
            sorted_data = data.sort_index(ascending=False)
            most_recent_date = sorted_data.index[0]
        else:
            # Find a date column
            date_col = None
            for col_name in ['date', 'Date', 'datetime', 'Datetime', 'time', 'Time']:
                if col_name in data.columns:
                    date_col = col_name
                    break
            if date_col is None:
                return False
            
            # Convert date column to datetime if it's not already
            if not pd.api.types.is_datetime64_any_dtype(data[date_col]):
                try:
                    data[date_col] = pd.to_datetime(data[date_col])
                except:
                    return False
            
            # Get most recent date from the data
            sorted_data = data.sort_values(by=date_col, ascending=False)
            most_recent_date = sorted_data.iloc[0][date_col]
        
        # Check if we have data for the last N trading days
        today = pd.Timestamp.now().normalize()
        days_difference = (today - most_recent_date).days
        
        # Count business days (exclude weekends) between most_recent_date and today
        business_days = 0
        current_date = most_recent_date
        while current_date < today:
            current_date += pd.Timedelta(days=1)
            # Skip weekends (Monday=0, Sunday=6)
            if current_date.dayofweek < 5:  # 0-4 are weekdays
                business_days += 1
        
        # Allow up to max_data_age BUSINESS days gap (weekends, holidays)
        self.logger.debug(f"Most recent data: {most_recent_date}, Today: {today}, Calendar days diff: {days_difference}, Business days diff: {business_days}")
        print(f"  Most recent data: {most_recent_date.strftime('%Y-%m-%d')}, Business days since: {business_days}")
        
        return business_days <= self.max_data_age
    
    def get_stock_data(self, symbol: str, date_ranges: List[Dict[str, str]]) -> Tuple[bool, Optional[pd.DataFrame]]:
        """Fetch stock data for a given symbol using various date ranges until successful."""
        # First try direct historical data approach
        try:
            hist_data = self.stock_fetcher.get_historical_data(symbol, None, None, force_refresh=self.force_refresh)
            if hist_data is not None and not hist_data.empty and len(hist_data) >= 30:
                hist_data = self._normalize_column_names(hist_data)
                # Check required columns before applying strategies
                required_columns = ['close', 'high', 'low']
                if all(col in hist_data.columns for col in required_columns):
                    # Verify data quality
                    if not hist_data['close'].isnull().any() and hist_data['close'].max() > hist_data['close'].min():
                        # Validate if data is recent enough
                        if self.validate_stock_data(hist_data):
                            return True, hist_data
                        else:
                            self.logger.warning(f"Stock {symbol} data is not recent (missing last 3 days)")
                            print(f"  Stock {symbol} data is not recent (missing last 3 days)")
                            return False, None
        except Exception as e:
            self.logger.error(f"Error with direct fetch for {symbol}: {str(e)}")
            print(f"  Error with direct fetch: {str(e)}")
        
        # If direct fetch failed, try with specific date ranges
        for date_range in date_ranges:
            self.logger.info(f"  Trying period: {date_range['desc']} for {symbol}")
            print(f"  Trying period: {date_range['desc']}")
            try:
                stock_data = self.stock_fetcher.fetch(symbol, data_type='historical', 
                                              start_date=date_range['start'], 
                                              end_date=date_range['end'],
                                              force_refresh=self.force_refresh)
                if stock_data is not None and isinstance(stock_data, pd.DataFrame) and not stock_data.empty:
                    stock_data = self._normalize_column_names(stock_data)
                    # Check for required columns before applying strategies
                    required_columns = ['close', 'high', 'low']
                    if all(col in stock_data.columns for col in required_columns):
                        # Validate if data is recent enough
                        if self.validate_stock_data(stock_data):
                            return True, stock_data
                        else:
                            self.logger.warning(f"Stock {symbol} data is not recent (missing last 3 days)")
                            print(f"  Stock {symbol} data is not recent (missing last 3 days)")
            except Exception as e:
                self.logger.error(f"  Error fetching data for {symbol}: {str(e)}")
                print(f"  Error: {str(e)}")
        self.logger.warning(f"No valid data available for {symbol}")
        print(f"  No valid data available for {symbol}")
        return False, None
    
    def _normalize_column_names(self, data: pd.DataFrame) -> pd.DataFrame:
        """Normalize column names from potentially Chinese to standard English names and normalize data types."""
        column_mapping = {}
        # Map various column names to standardized names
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
        # If we have column mappings, rename the columns
        if column_mapping:
            data = data.rename(columns=column_mapping)
            
        # Normalize data types to prevent mixed type errors
        try:
            # First, convert date column to datetime if it exists
            date_cols = ['date', 'Date', 'datetime', 'Datetime', 'time', 'Time']
            for col in date_cols:
                if col in data.columns:
                    data[col] = pd.to_datetime(data[col], errors='coerce')
                    if data[col].isnull().any():
                        self.logger.warning(f"Some date values could not be parsed in column {col}")
                    
            # Convert numeric columns to float
            numeric_cols = ['open', 'high', 'low', 'close', 'volume', 'turnover', 
                           'change', 'pct_change', 'amplitude']
            for col in numeric_cols:
                if col in data.columns:
                    data[col] = pd.to_numeric(data[col], errors='coerce')
                    
            # Ensure the index is properly set to a date column if exists
            if 'date' in data.columns and not data['date'].isnull().all():
                # Set the date as index if it's not already
                if not isinstance(data.index, pd.DatetimeIndex):
                    data = data.set_index('date')
                    self.logger.debug("Set 'date' column as DataFrame index")
            
            # Check if index is a mix of types and convert if needed
            if not isinstance(data.index, pd.DatetimeIndex):
                try:
                    # Try to convert the index to consistent type
                    if data.index.dtype == 'object':
                        # This could be a mix of strings and numbers
                        # First try to convert to datetime
                        try:
                            data.index = pd.to_datetime(data.index, errors='raise')
                            self.logger.debug("Converted index to datetime")
                        except:
                            # If that fails, try converting to numeric
                            try:
                                data.index = pd.to_numeric(data.index, errors='raise')
                                self.logger.debug("Converted index to numeric")
                            except:
                                # If all else fails, convert everything to strings
                                data.index = data.index.map(str)
                                self.logger.debug("Converted index to strings")
                except Exception as e:
                    self.logger.warning(f"Could not normalize index types: {e}")
                    
        except Exception as e:
            self.logger.error(f"Error normalizing data types: {e}")
            
        return data
