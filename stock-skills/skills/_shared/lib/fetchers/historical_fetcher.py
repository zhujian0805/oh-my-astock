import akshare as ak
import pandas as pd
import logging
import os
from typing import Optional, Tuple
from datetime import datetime, timedelta
from .base_fetcher import BaseFetcher
from ..utils.api_utils import retry_on_failure, get_last_business_day

class HistoricalFetcher(BaseFetcher):
    """Specialized fetcher for historical stock data"""
    
    def check_data_freshness(self, symbol: str, data: pd.DataFrame) -> Tuple[bool, Optional[str], Optional[str]]:
        """
        Check if historical data is up-to-date or needs updating
        
        Args:
            symbol: Stock symbol
            data: DataFrame with historical data
            
        Returns:
            Tuple of (is_fresh, start_date, end_date) where:
            - is_fresh: True if data is up-to-date
            - start_date: Start date for missing data (or None if fresh)
            - end_date: End date for missing data (or None if fresh)
        """
        if data is None or data.empty:
            # No data at all, need to fetch everything
            start_date = (datetime.now() - timedelta(days=180)).strftime('%Y-%m-%d')
            end_date = datetime.now().strftime('%Y-%m-%d')
            return False, start_date, end_date
        
        # Find date column
        date_col = None
        for col in ['date', 'Date', '日期', '时间', 'time', 'Time']:
            if col in data.columns:
                date_col = col
                break
                
        if date_col is None:
            # Can't find date column, treat as completely missing
            start_date = (datetime.now() - timedelta(days=180)).strftime('%Y-%m-%d')
            end_date = datetime.now().strftime('%Y-%m-%d')
            return False, start_date, end_date
            
        # Convert dates to datetime if needed
        if not pd.api.types.is_datetime64_any_dtype(data[date_col]):
            try:
                data[date_col] = pd.to_datetime(data[date_col])
            except Exception:
                # Couldn't convert dates, treat as missing
                start_date = (datetime.now() - timedelta(days=180)).strftime('%Y-%m-%d')
                end_date = datetime.now().strftime('%Y-%m-%d')
                return False, start_date, end_date
                
        # Get most recent date in data and today's date
        most_recent = data[date_col].max()
        today = pd.Timestamp.now().normalize()
        
        # Get the last business day (accounting for weekends)
        last_business_day = get_last_business_day(today)
        
        # If data contains the last business day's data, it's fresh
        if most_recent >= last_business_day:
            return True, None, None
            
        # Data needs updating, but we can keep what we have
        # and just fetch the missing part
        start_date = (most_recent + timedelta(days=1)).strftime('%Y-%m-%d')
        end_date = today.strftime('%Y-%m-%d')
        
        return False, start_date, end_date
    
    @retry_on_failure(max_retries=5, delay=5)
    def get_historical_data(self, symbol: str, start_date: Optional[str], end_date: Optional[str], 
                            force_refresh: bool = False) -> Optional[pd.DataFrame]:
        """
        Get historical stock data with improved caching
        
        Args:
            symbol: Stock symbol to fetch data for
            start_date: Start date for historical data
            end_date: End date for historical data
            force_refresh: Whether to force refresh the cache
            
        Returns:
            DataFrame with historical stock data
        """
        cache_path = self.cache_manager.get_cache_path('historical', f"{symbol}_{start_date}_{end_date}", stock_code=symbol)
        cached_data = self.cache_manager.load_cache(cache_path, force_refresh=force_refresh)
        
        if cached_data is not None:
            # We have valid cache - convert to DataFrame
            df = pd.DataFrame(cached_data)
            
            # Check if the cached data is fresh or needs updating
            is_fresh, missing_start, missing_end = self.check_data_freshness(symbol, df)
            
            if is_fresh:
                print(f"Using complete cached data for {symbol} from {start_date or 'earliest'} to {end_date or 'latest'}")
                return df
            elif missing_start and missing_end:
                print(f"Using partial cached data for {symbol}, fetching missing data from {missing_start} to {missing_end}")
                
                # Try to fetch just the missing data
                try:
                    missing_data = self._fetch_historical_data_direct(
                        symbol, missing_start, missing_end
                    )
                    
                    if missing_data is not None and not missing_data.empty:
                        # Normalize column names in both datasets
                        df = self._normalize_column_names(df)
                        missing_data = self._normalize_column_names(missing_data)
                        
                        # Find date column in both dataframes
                        date_col = None
                        for col in ['date', 'Date', '日期', '时间']:
                            if col in df.columns and col in missing_data.columns:
                                date_col = col
                                break
                                
                        if date_col is not None:
                            # Convert dates to datetime for proper comparison
                            if not pd.api.types.is_datetime64_any_dtype(df[date_col]):
                                df[date_col] = pd.to_datetime(df[date_col])
                            if not pd.api.types.is_datetime64_any_dtype(missing_data[date_col]):
                                missing_data[date_col] = pd.to_datetime(missing_data[date_col])
                            
                            # Combine the cached and new data
                            combined_data = pd.concat([df, missing_data])
                            
                            # Remove duplicates by date
                            combined_data = combined_data.drop_duplicates(subset=[date_col])
                            
                            # Sort by date
                            combined_data = combined_data.sort_values(date_col)
                            
                            # Update the cache with the combined data
                            self.cache_manager.save_cache(cache_path, combined_data)
                            
                            self.cache_manager.register_partial_hit()
                            return combined_data
                except Exception as e:
                    print(f"Error updating partial cache for {symbol}: {e}")
                    # Fall through to use cached data as-is
        
        # No valid cache or couldn't update partial cache - fetch complete data
        logging.info(f"Fetching fresh historical data for {symbol} using primary API: EastMoney (stock_zh_a_hist)...")
        
        data = self._fetch_historical_data_direct(symbol, start_date, end_date)
        
        if data is not None:
            self.cache_manager.save_cache(cache_path, data)
        return data
    
    def _fetch_historical_data_direct(self, symbol: str, start_date: Optional[str], end_date: Optional[str]) -> Optional[pd.DataFrame]:
        """
        Internal method to fetch historical data directly from API
        
        Args:
            symbol: Stock symbol to fetch data for
            start_date: Start date for historical data
            end_date: End date for historical data
            
        Returns:
            DataFrame with historical stock data
        """
        try:
            data = ak.stock_zh_a_hist(
                symbol=symbol,
                period="daily",
                start_date=start_date or "19700101",
                end_date=end_date or "21000101",
                adjust=""
            )
            logging.info(f"✅ Successfully fetched data from EastMoney for {symbol}")
            return data
        except Exception as e:
            error_str = str(e)
            # Check for the specific connection aborted error
            if "RemoteDisconnected('Remote end closed connection without response')" in error_str:
                print(f"⚠️ EastMoney API connection aborted. Trying fallback APIs for {symbol}...")
                # Use fallback API
                return self._get_historical_data_fallback(symbol, start_date, end_date)
            else:
                logging.error(f"❌ EastMoney API failed with error: {e}")
                # Re-raise other exceptions to be handled by the retry decorator
                raise
    
    def _calculate_price_change(self, df: pd.DataFrame) -> pd.DataFrame:
        """
        Calculate price change percentage based on formula:
        涨跌幅 (%) = [(当日收盘价 - 前一日收盘价) / 前一日收盘价] × 100%
        
        Args:
            df: DataFrame with price data
            
        Returns:
            DataFrame with added price change percentage column
        """
        # Make a copy to avoid modifying the original dataframe
        result = df.copy()
        
        # Find the column name for the closing price
        close_col = None
        for col in ['收盘', 'close', 'Close']:
            if col in result.columns:
                close_col = col
                break
                
        # Find the date column
        date_col = None
        for col in ['日期', 'date', 'Date']:
            if col in result.columns:
                date_col = col
                break
                
        if close_col and date_col:
            # Ensure date column is datetime for proper sorting
            if not pd.api.types.is_datetime64_any_dtype(result[date_col]):
                result[date_col] = pd.to_datetime(result[date_col])
                
            # Sort by date to ensure accurate previous day calculation
            result = result.sort_values(by=date_col)
            
            # Calculate previous day's closing price
            result['前一日收盘价'] = result[close_col].shift(1)
            
            # Calculate price change percentage
            result['涨跌幅'] = ((result[close_col] - result['前一日收盘价']) / result['前一日收盘价'] * 100)
            
            # Round to 2 decimal places
            result['涨跌幅'] = result['涨跌幅'].round(2)
            
            # Drop the temporary column
            result = result.drop('前一日收盘价', axis=1)
            
        return result
    
    def _calculate_price_change_amount(self, df: pd.DataFrame) -> pd.DataFrame:
        """
        Calculate price change amount based on formula:
        涨跌额 = 当日收盘价 - 前一日收盘价
        
        Args:
            df: DataFrame with price data
            
        Returns:
            DataFrame with added price change amount column
        """
        # Make a copy to avoid modifying the original dataframe
        result = df.copy()
        
        # Find the column name for the closing price
        close_col = None
        for col in ['收盘', 'close', 'Close']:
            if col in result.columns:
                close_col = col
                break
                
        # Find the date column
        date_col = None
        for col in ['日期', 'date', 'Date']:
            if col in result.columns:
                date_col = col
                break
                
        if close_col and date_col:
            # Ensure date column is datetime for proper sorting
            if not pd.api.types.is_datetime64_any_dtype(result[date_col]):
                result[date_col] = pd.to_datetime(result[date_col])
                
            # Sort by date to ensure accurate previous day calculation
            result = result.sort_values(by=date_col)
            
            # Calculate previous day's closing price
            result['前一日收盘价'] = result[close_col].shift(1)
            
            # Calculate price change amount
            result['涨跌额'] = result[close_col] - result['前一日收盘价']
            
            # Round to 2 decimal places
            result['涨跌额'] = result['涨跌额'].round(2)
            
            # Drop the temporary column
            result = result.drop('前一日收盘价', axis=1)
            
        return result
    
    def _calculate_amplitude(self, df: pd.DataFrame) -> pd.DataFrame:
        """
        Calculate price amplitude based on formula:
        振幅 (%) = [(当日最高价 - 当日最低价) ÷ 前一日收盘价] × 100%
        
        Args:
            df: DataFrame with price data
            
        Returns:
            DataFrame with added amplitude column
        """
        # Make a copy to avoid modifying the original dataframe
        result = df.copy()
        
        # Find the column names for high, low, and closing prices
        high_col = None
        low_col = None
        close_col = None
        
        for col in ['最高', 'high', 'High']:
            if col in result.columns:
                high_col = col
                break
                
        for col in ['最低', 'low', 'Low']:
            if col in result.columns:
                low_col = col
                break
                
        for col in ['收盘', 'close', 'Close']:
            if col in result.columns:
                close_col = col
                break
                
        # Find the date column
        date_col = None
        for col in ['日期', 'date', 'Date']:
            if col in result.columns:
                date_col = col
                break
                
        if high_col and low_col and close_col and date_col:
            # Ensure date column is datetime for proper sorting
            if not pd.api.types.is_datetime64_any_dtype(result[date_col]):
                result[date_col] = pd.to_datetime(result[date_col])
                
            # Sort by date to ensure accurate previous day calculation
            result = result.sort_values(by=date_col)
            
            # Calculate previous day's closing price
            result['前一日收盘价'] = result[close_col].shift(1)
            
            # Calculate amplitude
            result['振幅'] = ((result[high_col] - result[low_col]) / result['前一日收盘价'] * 100)
            
            # Round to 2 decimal places
            result['振幅'] = result['振幅'].round(2)
            
            # Drop the temporary column
            result = result.drop('前一日收盘价', axis=1)
            
        return result
    
    def _calculate_price_metrics(self, df: pd.DataFrame) -> pd.DataFrame:
        """
        Calculate various price metrics including price change percentage
        
        Args:
            df: DataFrame with price data
            
        Returns:
            DataFrame with added metrics
        """
        # Calculate price change percentage
        df = self._calculate_price_change(df)
        # Calculate price change amount
        df = self._calculate_price_change_amount(df)
        # Calculate amplitude
        df = self._calculate_amplitude(df)
        return df
    
    def _get_historical_data_fallback(self, symbol: str, start_date: Optional[str], end_date: Optional[str]) -> Optional[pd.DataFrame]:
        """
        Fallback method for fetching historical data using alternative API endpoints.
        
        Args:
            symbol: Stock symbol to fetch data for
            start_date: Start date for historical data
            end_date: End date for historical data
            
        Returns:
            DataFrame with historical stock data from fallback API
        """
        adjusted_symbol = symbol
        if len(symbol) == 6:
            if symbol.startswith('6'):
                adjusted_symbol = f"sh{symbol}"
            else:
                adjusted_symbol = f"sz{symbol}"
        
        logging.info(f"Attempting first fallback API: Tencent (QQ) Finance (stock_zh_a_hist_tx) with symbol {adjusted_symbol}...")
        try:
            data = ak.stock_zh_a_hist_tx(
                symbol=adjusted_symbol,
                start_date=start_date or "19700101",
                end_date=end_date or "21000101",
                adjust=""
            )
            
            tx_column_mapping = {
                'date': '日期',
                'open': '开盘',
                'high': '最高',
                'low': '最低',
                'close': '收盘',
                'amount': '成交量',
            }
            
            if 'date' in data.columns:
                data = data.rename(columns=tx_column_mapping)
                # Calculate price metrics (percentage and amount)
                data = self._calculate_price_metrics(data)

                if '成交量' in data.columns:
                    data['成交量'] = data['成交量'] * 100
                
                if '成交额' not in data.columns and '成交量' in data.columns and '收盘' in data.columns:
                    data['成交额'] = data['成交量'] * data['收盘']
            
            logging.info(f"✅ Successfully fetched data from Tencent (QQ) Finance for {symbol}")
            return data
            
        except Exception as e:
            logging.error(f"❌ Tencent (QQ) Finance API failed: {e}")
            print("Trying second fallback API from Sina Finance...")
            
            try:
                data = ak.stock_zh_a_daily(
                    symbol=adjusted_symbol,
                    start_date=start_date or "19700101",
                    end_date=end_date or "21000101",
                    adjust=""
                )
                
                column_mapping = {
                    'date': '日期',
                    'open': '开盘',
                    'high': '最高',
                    'low': '最低',
                    'close': '收盘',
                    'volume': '成交量',
                    'amount': '成交额',
                    'turnover': '换手率'
                }
                
                if 'date' in data.columns:
                    data = data.rename(columns=column_mapping)
                
                logging.info(f"✅ Successfully fetched data from Sina Finance for {symbol}")
                return data
                
            except Exception as e2:
                logging.error(f"❌ Sina Finance API also failed for {symbol}: {e2}")
                return None
    
    def check_and_update_file_data(self, file_path: str, symbol: str) -> Optional[pd.DataFrame]:
        """
        Check if historical data in a file is up-to-date and update it if necessary
        
        Args:
            file_path: Path to the file containing historical data
            symbol: Stock symbol for the data
            
        Returns:
            DataFrame with up-to-date historical data
        """
        existing_data = None
        
        # Check if file exists and load data
        if os.path.exists(file_path):
            try:
                # Try to load data based on file extension
                if file_path.endswith('.csv'):
                    existing_data = pd.read_csv(file_path)
                elif file_path.endswith('.xlsx') or file_path.endswith('.xls'):
                    existing_data = pd.read_excel(file_path)
                elif file_path.endswith('.parquet'):
                    existing_data = pd.read_parquet(file_path)
                elif file_path.endswith('.pickle') or file_path.endswith('.pkl'):
                    existing_data = pd.read_pickle(file_path)
                else:
                    logging.warning(f"Unsupported file format for {file_path}")
                    return None
                
                logging.info(f"Loaded existing data from {file_path}")
            except Exception as e:
                logging.error(f"Error loading data from {file_path}: {e}")
                existing_data = None
        
        # Check if data is fresh or needs updating
        is_fresh, start_date, end_date = self.check_data_freshness(symbol, existing_data)
        
        if is_fresh:
            logging.info(f"Historical data for {symbol} in {file_path} is up-to-date")
            return existing_data
        
        # Data needs updating - fetch missing data
        logging.info(f"Fetching missing data for {symbol} from {start_date} to {end_date}")
        missing_data = self.get_historical_data(symbol, start_date, end_date)
        
        if missing_data is None or missing_data.empty:
            logging.warning(f"Could not fetch missing data for {symbol}")
            return existing_data
        
        # Combine existing and missing data
        if existing_data is not None and not existing_data.empty:
            # Normalize column names in both datasets
            existing_data = self._normalize_column_names(existing_data)
            missing_data = self._normalize_column_names(missing_data)
            
            # Find date column in both dataframes
            date_col = None
            for col in ['date', 'Date', '日期', '时间']:
                if col in existing_data.columns and col in missing_data.columns:
                    date_col = col
                    break
            
            if date_col is not None:
                # Convert dates to datetime for proper comparison
                if not pd.api.types.is_datetime64_any_dtype(existing_data[date_col]):
                    existing_data[date_col] = pd.to_datetime(existing_data[date_col])
                if not pd.api.types.is_datetime64_any_dtype(missing_data[date_col]):
                    missing_data[date_col] = pd.to_datetime(missing_data[date_col])
                
                # Combine the existing and new data
                combined_data = pd.concat([existing_data, missing_data])
                
                # Remove duplicates by date
                combined_data = combined_data.drop_duplicates(subset=[date_col])
                
                # Sort by date
                combined_data = combined_data.sort_values(date_col)
                
                logging.info(f"Combined existing and new data for {symbol}")
            else:
                logging.warning(f"Could not find common date column in data for {symbol}")
                combined_data = missing_data
        else:
            combined_data = missing_data
            logging.info(f"Using only new data for {symbol} as no existing data was found")
        
        # Write combined data back to file
        try:
            # Save based on file extension
            if file_path.endswith('.csv'):
                combined_data.to_csv(file_path, index=False)
            elif file_path.endswith('.xlsx') or file_path.endswith('.xls'):
                combined_data.to_excel(file_path, index=False)
            elif file_path.endswith('.parquet'):
                combined_data.to_parquet(file_path, index=False)
            elif file_path.endswith('.pickle') or file_path.endswith('.pkl'):
                combined_data.to_pickle(file_path)
            else:
                # Default to CSV if extension is not recognized
                combined_data.to_csv(file_path, index=False)
                
            logging.info(f"Successfully wrote updated data to {file_path}")
        except Exception as e:
            logging.error(f"Error writing data to {file_path}: {e}")
        
        return combined_data
    
    def _normalize_column_names(self, df: pd.DataFrame) -> pd.DataFrame:
        """
        Normalize column names to ensure consistency when combining datasets
        
        Args:
            df: DataFrame to normalize
            
        Returns:
            DataFrame with normalized column names
        """
        # Copy the dataframe to avoid modifying the original
        result = df.copy()
        
        # Map of common column name variations
        column_mapping = {
            # Date columns
            'Date': 'date', 'DATE': 'date', '日期': 'date', '时间': 'date', 'Time': 'date',
            # Price columns
            'Open': 'open', 'OPEN': 'open', '开盘': 'open', '开盘价': 'open',
            'High': 'high', 'HIGH': 'high', '最高': 'high', '最高价': 'high',
            'Low': 'low', 'LOW': 'low', '最低': 'low', '最低价': 'low',
            'Close': 'close', 'CLOSE': 'close', '收盘': 'close', '收盘价': 'close',
            # Volume columns
            'Volume': 'volume', 'VOLUME': 'volume', '成交量': 'volume',
            # Amount columns
            'Amount': 'amount', 'AMOUNT': 'amount', '成交额': 'amount',
            # Change columns
            'Change': 'change', 'CHANGE': 'change', '涨跌幅': 'change', '涨跌': 'change',
            'ChangeAmount': 'change_amount', '涨跌额': 'change_amount',
            # Other columns
            'Turnover': 'turnover', 'TURNOVER': 'turnover', '换手率': 'turnover',
            'Amplitude': 'amplitude', '振幅': 'amplitude'
        }
        
        # Rename columns if they exist in the dataframe
        rename_dict = {}
        for col in result.columns:
            if col in column_mapping:
                rename_dict[col] = column_mapping[col]
        
        if rename_dict:
            result = result.rename(columns=rename_dict)
            
        return result
