#!/usr/bin/env python

import akshare as ak
import psycopg2.pool
import psycopg2.extras
import pandas as pd
from datetime import datetime
import time
from concurrent.futures import ProcessPoolExecutor, ThreadPoolExecutor
import os
import logging
import argparse
import inspect
import threading
import json

# Add imports for historical fetcher
from lib.fetchers.historical_fetcher import HistoricalFetcher
from lib.cache.cache_manager import CacheManager

class StockHistorySaver:
    """Class for fetching and saving stock historical data to local storage and/or database"""
    
    def __init__(self, local_storage_dir='./data/stock_history', db_params=None, debug=False, 
                 num_workers=20, chunk_size=100):
        """Initialize the StockHistorySaver
        
        Args:
            local_storage_dir (str): Directory for local storage of historical data
            db_params (dict): Database connection parameters
            debug (bool): Enable debug mode
            num_workers (int): Number of workers for parallel processing
            chunk_size (int): Number of stocks to process in each chunk
        """
        self.local_storage_dir = local_storage_dir
        self.debug = debug
        self.num_workers = num_workers
        self.chunk_size = chunk_size
        
        # Set up logger
        self.logger = self._setup_logger()
        
        # Create directory for local storage
        os.makedirs(self.local_storage_dir, exist_ok=True)
        
        # Thread-safe lock for directory creation
        self.dir_creation_lock = threading.Lock()
        
        # Thread-local storage for fetchers
        self.thread_local = threading.local()
        
        # Database connection parameters
        if db_params is None:
            self.db_params = {
                "host": os.environ.get("PG_HOST", "localhost"),
                "user": os.environ.get("PG_USER", "stock"),
                "password": os.getenv("PG_PASSWORD"),
                "database": os.environ.get("PG_DATABASE", "stock")
            }
        else:
            self.db_params = db_params
            
        self.connection_pool = None
        self.logger.debug(f"Database parameters initialized: host={self.db_params['host']}, user={self.db_params['user']}, database={self.db_params['database']}")

    def _setup_logger(self):
        """Configure and return a logger"""
        logger = logging.getLogger('stock_fetcher')
        log_level = logging.DEBUG if self.debug else logging.WARNING
        logger.setLevel(log_level)
        
        # Create console handler if not already present
        if not logger.handlers:
            # Create console handler
            ch = logging.StreamHandler()
            ch.setLevel(log_level)
            
            # Create formatter with filename and line number
            formatter = logging.Formatter('%(asctime)s - %(name)s - %(levelname)s - %(filename)s:%(lineno)d - %(message)s')
            ch.setFormatter(formatter)
            
            # Add handler to logger
            logger.addHandler(ch)
            
            # Create file handler for errors
            fh = logging.FileHandler('stock_fetcher_errors.log')
            fh.setLevel(logging.ERROR)
            fh.setFormatter(formatter)
            logger.addHandler(fh)
        
        return logger
        
    def get_connection_pool(self):
        """Get or create a database connection pool"""
        if self.connection_pool is None:
            self.logger.debug("Creating new database connection pool")
            self.connection_pool = psycopg2.pool.ThreadedConnectionPool(
                minconn=5,
                maxconn=20,
                **self.db_params
            )
            self.logger.info("Database connection pool created successfully")
        return self.connection_pool

    def get_historical_fetcher(self):
        """Get or create a historical fetcher with cache manager using thread-local storage"""
        if not hasattr(self.thread_local, 'fetcher'):
            self.logger.debug(f"Creating new historical fetcher for thread {threading.current_thread().name}")
            cache_dir = '/tmp/stock_api_cache'
            os.makedirs(cache_dir, exist_ok=True)
            cache_manager = CacheManager(cache_dir)
            self.thread_local.fetcher = HistoricalFetcher(cache_manager, retries=3, delay=2)
            self.logger.debug(f"Historical fetcher created for thread {threading.current_thread().name}")
        return self.thread_local.fetcher
    
    def validate_numeric(self, value, precision, scale):
        """Validate and round numeric values to fit within PostgreSQL numeric constraints"""
        try:
            if pd.isna(value):
                return 0.0
            max_value = 10 ** (precision - scale) - 10 ** (-scale)
            value = float(value)
            if abs(value) > max_value:
                # For percentage values over 100%, cap at max value
                return max_value if value > 0 else -max_value
            return round(value, scale)
        except:
            return 0.0

    def validate_percentage(self, value):
        """Validate and round percentage values to fit within numeric(5,2) constraints"""
        try:
            if pd.isna(value):
                return 0.0
            value = float(value)
            # Cap at 999.99%
            return min(max(round(value, 2), -999.99), 999.99)
        except:
            return 0.0

    def load_from_local_json(self, stock_code):
        """Load stock data from a local JSON file"""
        try:
            # Define file path
            file_path = os.path.join(self.local_storage_dir, f"{stock_code}.json")
            
            # Check if file exists
            if not os.path.exists(file_path):
                self.logger.debug(f"No local data found for {stock_code}")
                return None
            
            # Load from file
            with open(file_path, 'r') as f:
                json_data = f.read()
            
            # Convert JSON to DataFrame
            df = pd.read_json(json_data, orient='records')
            
            # Ensure date column is datetime
            if '日期' in df.columns:
                df['日期'] = pd.to_datetime(df['日期'])
            
            self.logger.debug(f"Loaded {len(df)} records for {stock_code} from {file_path}")
            return df
        except Exception as e:
            self.logger.error(f"Error loading {stock_code} from local JSON: {str(e)}", exc_info=True)
            return None

    def save_to_local_json(self, stock_code, data_df):
        """Save stock data to a local JSON file in a thread-safe manner"""
        try:
            # Create directory if it doesn't exist - use lock to prevent race conditions
            with self.dir_creation_lock:
                if not os.path.exists(self.local_storage_dir):
                    self.logger.debug(f"Creating directory {self.local_storage_dir}")
                    os.makedirs(self.local_storage_dir, exist_ok=True)
            
            # Define file path
            file_path = os.path.join(self.local_storage_dir, f"{stock_code}.json")
            
            # Convert DataFrame to JSON format - do this computation before file operations
            json_data = data_df.to_json(orient='records', date_format='iso')
            
            # Use a temp file to ensure atomic write operation
            temp_file_path = file_path + '.tmp'
            
            # Write to temp file first
            with open(temp_file_path, 'w') as f:
                f.write(json_data)
                
            # Rename temp file to actual file (atomic operation on most file systems)
            os.replace(temp_file_path, file_path)
                
            self.logger.debug(f"Saved {len(data_df)} records for {stock_code} to {file_path}")
            return True
        except Exception as e:
            self.logger.error(f"Error saving {stock_code} to local JSON: {str(e)}", exc_info=True)
            return False

    def merge_stock_data(self, existing_df, new_df):
        """Merge existing data with new data, keeping only unique dates"""
        if existing_df is None or existing_df.empty:
            return new_df
        
        if new_df is None or new_df.empty:
            return existing_df
        
        # Combine DataFrames
        combined_df = pd.concat([existing_df, new_df])
        
        # Drop duplicates based on date
        combined_df = combined_df.drop_duplicates(subset=['日期'], keep='last')
        
        # Sort by date
        combined_df = combined_df.sort_values(by='日期')
        
        return combined_df

    def convert_df_to_values(self, stock_code, df):
        """Convert DataFrame to values for database insertion"""
        values = [
            (
                row['日期'], 
                stock_code, 
                self.validate_numeric(row.get('开盘', 0), 10, 2),
                self.validate_numeric(row.get('收盘', 0), 10, 2),
                self.validate_numeric(row.get('最高', 0), 10, 2),
                self.validate_numeric(row.get('最低', 0), 10, 2),
                int(row.get('成交量', 0)) if pd.notna(row.get('成交量', 0)) else 0,
                self.validate_numeric(row.get('成交额', 0), 15, 2),
                self.validate_percentage(row.get('振幅', 0)),
                self.validate_percentage(row.get('涨跌幅', 0)),
                self.validate_numeric(row.get('涨跌额', 0), 10, 2),
                self.validate_percentage(row.get('换手率', 0))
            )
            for idx, row in df.iterrows()
        ]
        return values

    def fetch_stock_data(self, stock_code):
        """Fetch stock data using HistoricalFetcher and save to local JSON
        
        Returns:
            pandas.DataFrame: The fetched stock data
            None: If no data could be fetched
        """
        try:
            self.logger.info(f"Fetching stock: {stock_code} in thread {threading.current_thread().name}")
            
            # Load existing data if available
            existing_data = self.load_from_local_json(stock_code)
                
            # Determine date range to fetch (if we have existing data)
            start_date = None
            end_date = None
            
            if existing_data is not None and not existing_data.empty:
                # Get the day after the latest date in existing data
                latest_date = existing_data['日期'].max()
                start_date = (latest_date + pd.Timedelta(days=1)).strftime('%Y-%m-%d')
                self.logger.debug(f"Found existing data for {stock_code}, fetching from {start_date}")
            
            # Get the historical fetcher
            fetcher = self.get_historical_fetcher()
            
            # Use the fetcher to get historical data
            self.logger.debug(f"Requesting historical data for {stock_code} from {start_date} to {end_date}")
            hist_data = fetcher.get_historical_data(stock_code, start_date, end_date, force_refresh=False)
            
            if hist_data is None or hist_data.empty:
                self.logger.warning(f"No new data found for stock {stock_code}")
                # If we have existing data, return it
                if existing_data is not None and not existing_data.empty:
                    self.logger.debug(f"Using existing data for {stock_code}")
                    return existing_data
                return None
                
            self.logger.debug(f"Retrieved {len(hist_data)} records for {stock_code}")
            
            # Ensure hist_data has the required columns 
            # (HistoricalFetcher may return different column names)
            column_map = {
                'date': '日期',
                'open': '开盘',
                'close': '收盘',
                'high': '最高',
                'low': '最低',
                'volume': '成交量',
                'amount': '成交额',
                'amplitude': '振幅',
                'pct_change': '涨跌幅',
                'change': '涨跌额',
                'turnover': '换手率'
            }
            
            # Rename columns if needed
            for eng_col, cn_col in column_map.items():
                if eng_col in hist_data.columns and cn_col not in hist_data.columns:
                    self.logger.debug(f"Mapping column {eng_col} to {cn_col}")
                    hist_data[cn_col] = hist_data[eng_col]
            
            # Ensure date column is datetime
            if '日期' in hist_data.columns:
                self.logger.debug("Converting '日期' column to datetime")
                hist_data['日期'] = pd.to_datetime(hist_data['日期'])
            elif 'date' in hist_data.columns:
                self.logger.debug("Converting 'date' column to datetime and renaming to '日期'")
                hist_data['日期'] = pd.to_datetime(hist_data['date'])
            
            # Merge with existing data if available
            if existing_data is not None and not existing_data.empty:
                self.logger.debug(f"Merging {len(hist_data)} new records with {len(existing_data)} existing records for {stock_code}")
                merged_data = self.merge_stock_data(existing_data, hist_data)
                self.logger.debug(f"Merged data has {len(merged_data)} records for {stock_code}")
                
                # Save merged data to local storage
                self.save_to_local_json(stock_code, merged_data)
                
                result_data = merged_data
            else:
                # Save new data to local storage
                self.save_to_local_json(stock_code, hist_data)
                result_data = hist_data
            
            time.sleep(0.5)  # Rate limiting
            return result_data
            
        except Exception as e:
            self.logger.error(f"Error fetching stock {stock_code}: {str(e)}", exc_info=True)
            return None
    
    def fetch_and_save_to_db(self, stock_code):
        """Fetch stock data and save to database
        
        Returns:
            list: Database-ready values if successful
            None: If fetching failed
        """
        data_df = self.fetch_stock_data(stock_code)
        if data_df is not None and not data_df.empty:
            values = self.convert_df_to_values(stock_code, data_df)
            return values
        return None
    
    def bulk_insert_to_db(self, all_values):
        """Insert all collected data to database in one transaction"""
        max_retries = 3
        retry_delay = 2
        
        for attempt in range(max_retries):
            conn = None
            try:
                self.logger.debug(f"Database insertion attempt {attempt + 1} of {max_retries}")
                pool = self.get_connection_pool()
                conn = pool.getconn()
                conn.set_session(autocommit=False)
                cursor = conn.cursor()
                
                insert_query = """
                    INSERT INTO stock.stock_zh_a_hist 
                    (date, stock_code, open_price, close_price, high_price, low_price,
                     volume, turnover, amplitude, price_change_rate, price_change, turnover_rate)
                    VALUES %s
                    ON CONFLICT (date, stock_code) DO UPDATE SET
                        open_price = EXCLUDED.open_price,
                        close_price = EXCLUDED.close_price,
                        high_price = EXCLUDED.high_price,
                        low_price = EXCLUDED.low_price,
                        volume = EXCLUDED.volume,
                        turnover = EXCLUDED.turnover,
                        amplitude = EXCLUDED.amplitude,
                        price_change_rate = EXCLUDED.price_change_rate,
                        price_change = EXCLUDED.price_change,
                        turnover_rate = EXCLUDED.turnover_rate
                """
                
                # Flatten all values into a single list
                flat_values = [item for sublist in all_values if sublist for item in sublist]
                
                if flat_values:
                    self.logger.debug(f"Executing batch insert of {len(flat_values)} records")
                    psycopg2.extras.execute_values(cursor, insert_query, flat_values)
                    conn.commit()
                    self.logger.info(f"Successfully inserted {len(flat_values)} records")
                    cursor.close()
                    pool.putconn(conn)
                    return True
                else:
                    self.logger.warning(f"No values to insert")
                    pool.putconn(conn)
                    return True
                    
            except (psycopg2.OperationalError, psycopg2.InterfaceError) as e:
                # Get current file name and line number for detailed error logging
                frame = inspect.currentframe()
                line_number = frame.f_lineno
                file_name = os.path.basename(__file__)
                self.logger.error(f"Database error at {file_name}:{line_number} on attempt {attempt + 1}: {str(e)}")
                
                if conn is not None:
                    try:
                        self.logger.debug(f"Rolling back transaction at {file_name}:{line_number}")
                        conn.rollback()
                        pool.putconn(conn, close=True)
                    except Exception as ex:
                        self.logger.error(f"Error during rollback at {file_name}:{line_number}: {str(ex)}")
                if attempt < max_retries - 1:
                    wait_time = retry_delay * (attempt + 1)
                    self.logger.info(f"Retrying in {wait_time} seconds... at {file_name}:{line_number}")
                    time.sleep(wait_time)
                    continue
            except Exception as e:
                frame = inspect.currentframe()
                line_number = frame.f_lineno
                file_name = os.path.basename(__file__)
                self.logger.error(f"Error during bulk insert at {file_name}:{line_number}: {str(e)}", exc_info=True)
                
                if conn is not None:
                    try:
                        conn.rollback()
                        pool.putconn(conn)
                    except Exception as ex:
                        self.logger.error(f"Error during rollback at {file_name}:{line_number}: {str(ex)}")
                return False
        return False

    def fetch_stock_codes(self):
        """Fetch the list of stock codes
        
        Returns:
            list: List of stock codes
        """
        file_name = os.path.basename(__file__)
        self.logger.info("Fetching list of stocks")
        
        # Try primary method first
        try:
            self.logger.debug("Attempting to fetch stock codes using stock_zh_a_spot_em")
            stock_df = ak.stock_zh_a_spot_em()
            stock_codes = stock_df['代码'].tolist()
            self.logger.info(f"Successfully retrieved {len(stock_codes)} stock codes using stock_zh_a_spot_em")
            
            if self.debug:
                self.logger.debug(f"First 10 stock codes: {stock_codes[:10]}")
                
            return stock_codes
        except Exception as e:
            frame = inspect.currentframe()
            line_number = frame.f_lineno
            self.logger.warning(f"Primary method stock_zh_a_spot_em failed at {file_name}:{line_number}: {str(e)}")
            self.logger.info("Trying fallback method stock_zh_a_spot")
            
            # Try fallback method
            try:
                stock_df = ak.stock_zh_a_spot()
                stock_codes = stock_df['代码'].tolist()
                self.logger.info(f"Successfully retrieved {len(stock_codes)} stock codes using fallback method stock_zh_a_spot")
                
                if self.debug:
                    self.logger.debug(f"First 10 stock codes from fallback: {stock_codes[:10]}")
                    
                return stock_codes
            except Exception as fallback_error:
                self.logger.error(f"Fallback method stock_zh_a_spot also failed at {file_name}:{inspect.currentframe().f_lineno}: {str(fallback_error)}", 
                            exc_info=True)
                return []

    def process_chunk(self, chunk, processed_chunks):
        """Process a single chunk of stock codes"""
        file_name = os.path.basename(__file__)
        frame = inspect.currentframe()
        line_number = frame.f_lineno
        
        self.logger.info(f"Processing chunk {processed_chunks + 1} with {len(chunk)} stocks at {file_name}:{line_number}")
        
        if self.debug:
            self.logger.debug(f"Stock codes in current chunk: {chunk}")
        
        self.logger.debug("Submitting chunk to process pool")
        chunk_results = list(executor.map(self.fetch_stock_data, chunk))
        valid_results = [r for r in chunk_results if r]
        
        self.logger.debug(f"Received {len(valid_results)} valid results from {len(chunk)} stocks")
        
        chunk_success = True
        if valid_results:
            self.logger.info(f"Inserting chunk {processed_chunks + 1} with {len(valid_results)} stocks")
            chunk_success = self.bulk_insert_to_db(valid_results)
            if not chunk_success:
                self.logger.error(f"Failed to insert chunk {processed_chunks + 1}")
        else:
            self.logger.warning(f"No valid data found in chunk {processed_chunks + 1}")
        
        self.logger.debug("Applying rate limiting between chunks")
        time.sleep(1)  # Delay between chunks
        
        return chunk_success

    def process_stock_chunks(self, stock_codes):
        """Process all stock codes in chunks using a thread pool
        
        Args:
            stock_codes (list): List of stock codes to process
            
        Returns:
            bool: True if all chunks were processed successfully
        """
        file_name = os.path.basename(__file__)
        self.logger.info(f"Starting data processing with {self.num_workers} threads")
        
        total_success = True
        processed_chunks = 0
        
        with ThreadPoolExecutor(max_workers=self.num_workers) as executor:
            frame = inspect.currentframe()
            line_number = frame.f_lineno
            self.logger.debug(f"Thread pool executor created with {self.num_workers} workers at {file_name}:{line_number}")
            
            for i in range(0, len(stock_codes), self.chunk_size):
                chunk = stock_codes[i:i + self.chunk_size]
                
                # Use a list comprehension to get results
                chunk_results = list(executor.map(self.fetch_stock_data, chunk))
                valid_results = [r for r in chunk_results if r is not None]
                
                self.logger.info(f"Processed chunk {processed_chunks + 1} ({i + len(chunk)} of {len(stock_codes)} stocks)")
                processed_chunks += 1
                
                # Save to database if needed
                if hasattr(self, 'save_to_db') and self.save_to_db and valid_results:
                    db_values = [self.convert_df_to_values(code, df) for code, df in zip(chunk, valid_results) if df is not None]
                    chunk_success = self.bulk_insert_to_db(db_values)
                    if not chunk_success:
                        total_success = False
                
                # Apply rate limiting between chunks
                time.sleep(1)
        
        if total_success:
            self.logger.info("All chunks were processed and saved successfully")
        else:
            self.logger.warning("Some chunks failed to save")
        
        return total_success
    
    def cleanup_resources(self):
        """Clean up all resources"""
        self.logger.info("Cleaning up resources")
        
        if self.connection_pool:
            self.logger.info("Closing database connection pool")
            self.connection_pool.closeall()
            self.logger.debug("Database connection pool closed")
    
    def save_stock_history(self, stock_codes=None, save_to_db=False):
        """Save stock history data for all or specified stock codes
        
        Args:
            stock_codes (list, optional): List of stock codes. If None, all stock codes will be fetched.
            save_to_db (bool): Whether to save data to database
            
        Returns:
            bool: True if all operations were successful
        """
        try:
            self.logger.info("Starting stock data collection process")
            self.save_to_db = save_to_db
            
            # Initialize database connection if needed
            if save_to_db:
                self.get_connection_pool()
            
            # Fetch stock codes if not provided
            if stock_codes is None:
                stock_codes = self.fetch_stock_codes()
            
            if not stock_codes:
                self.logger.error("No stock codes found, exiting")
                return False
            
            # Process stock data in chunks
            success = self.process_stock_chunks(stock_codes)
            return success
            
        except Exception as e:
            self.logger.critical(f"Critical error in save_stock_history: {str(e)}", exc_info=True)
            return False
        
        finally:
            # Clean up resources
            self.cleanup_resources()
            self.logger.info("Stock history save operation completed")

# Keep the original script functionality
def main():
    # Set up argument parser
    parser = argparse.ArgumentParser(description='Fetch and save stock historical data')
    parser.add_argument('--debug', action='store_true', help='Enable debug mode')
    parser.add_argument('--local-storage', action='store_true', help='Save historical data to local JSON files')
    parser.add_argument('--local-storage-dir', default='./data/stock_history', help='Directory for local storage of historical data')
    parser.add_argument('--skip-db', action='store_true', help='Skip saving to database')
    args = parser.parse_args()
    
    # Create stock history saver
    saver = StockHistorySaver(
        local_storage_dir=args.local_storage_dir,
        debug=args.debug
    )
    
    # Save stock history
    saver.save_stock_history(save_to_db=not args.skip_db)

if __name__ == "__main__":
    main()




