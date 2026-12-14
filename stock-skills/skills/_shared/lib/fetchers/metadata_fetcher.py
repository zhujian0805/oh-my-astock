import akshare as ak
import pandas as pd
import logging
from typing import Optional, Dict, List, Any
from .base_fetcher import BaseFetcher
from ..utils.api_utils import retry_on_failure
import adata  # Added import for adata package

class MetadataFetcher(BaseFetcher):
    """Specialized fetcher for stock metadata (names, codes, information)"""
    
    def __init__(self, *args, **kwargs):
        super().__init__(*args, **kwargs)
        self._stock_names_map = None
    
    def get_all_stock_names(self, force_refresh: bool = False) -> dict:
        """
        Get a mapping of all stock codes to their names
        
        Args:
            force_refresh: Whether to force refresh the cache
            
        Returns:
            Dictionary mapping stock codes to names
        """
        if self._stock_names_map is not None:
            return self._stock_names_map
            
        cache_path = self.cache_manager.get_cache_path('stock_names', 'all')
        cached_data = self.cache_manager.load_cache(cache_path, cache_time=3600, force_refresh=force_refresh)
        
        if cached_data is not None:
            self._stock_names_map = cached_data
            return cached_data
            
        try:
            from .realtime_fetcher import RealtimeFetcher
            realtime_fetcher = RealtimeFetcher(self.cache_manager, self.max_retries, self.retry_delay)
            stock_data = realtime_fetcher.get_realtime_data()
            
            if stock_data is None or stock_data.empty:
                print("Failed to fetch stock data for name mapping")
                return {}
                
            name_cols = ['名称', '股票名称', '证券名称']
            code_cols = ['代码', '股票代码', '证券代码']
            
            name_col = next((col for col in name_cols if col in stock_data.columns), None)
            code_col = next((col for col in code_cols if col in stock_data.columns), None)
            
            if name_col is None or code_col is None:
                print(f"Could not find name/code columns in data. Available columns: {stock_data.columns.tolist()}")
                return {}
                
            names_map = dict(zip(stock_data[code_col], stock_data[name_col]))
            
            self.cache_manager.save_cache(cache_path, names_map)
            self._stock_names_map = names_map
            
            print(f"Successfully created name mapping for {len(names_map)} stocks")
            return names_map
            
        except Exception as e:
            print(f"Error creating stock name mapping: {e}")
            return {}
    
    def get_stock_name(self, symbol: str) -> str:
        """
        Get the name of a specific stock
        
        Args:
            symbol: Stock symbol to get name for
            
        Returns:
            Stock name, or a default name if not found
        """
        names_map = self.get_all_stock_names()
        if symbol in names_map:
            return names_map[symbol]
            
        try:
            stock_info = self.get_stock_info(symbol)
            if stock_info and '股票简称' in stock_info:
                return stock_info['股票简称']
        except Exception as e:
            print(f"Error getting individual stock name for {symbol}: {e}")
            
        return f"Unknown-{symbol}"
    
    @retry_on_failure(max_retries=5, delay=5)
    def get_stock_info(self, symbol: str, force_refresh: bool = False) -> dict:
        """
        Get detailed information for a specific stock
        
        Args:
            symbol: Stock symbol to get info for (with or without market prefix)
            force_refresh: Whether to force refresh the cache
            
        Returns:
            Dictionary with stock information
        """
        # Extract only the numeric part of the symbol (more general approach)
        import re
        clean_symbol = re.sub(r'^[A-Za-z]+', '', symbol)
        
        # Use original symbol for cache path to maintain consistent caching
        cache_path = self.cache_manager.get_cache_path('info', symbol, stock_code=symbol)
        cached_data = self.cache_manager.load_cache(cache_path, force_refresh=force_refresh)
        if cached_data is not None:
            return cached_data

        try:
            # Use clean symbol (without prefix) for API call
            info_df = ak.stock_individual_info_em(symbol=clean_symbol)
            if isinstance(info_df, pd.DataFrame) and not info_df.empty:
                result = dict(zip(info_df['item'], info_df['value']))
                self.cache_manager.save_cache(cache_path, result)
                return result
            return {}
        except Exception as e:
            print(f"Error fetching stock info for {symbol} (clean: {clean_symbol}): {e}")
            return {}
    
    def get_all_stock_codes(self, force_refresh: bool = False) -> List[str]:
        """
        Get a list of all stock codes
        
        Args:
            force_refresh: Whether to force refresh the cache
            
        Returns:
            List of stock codes
        """
        cache_path = self.cache_manager.get_cache_path('stock_codes', 'all')
        cached_data = self.cache_manager.load_cache(cache_path, cache_time=3600, force_refresh=force_refresh)
        if cached_data is not None:
            return cached_data

        try:
            stock_list = ak.stock_info_a_code_name()
            codes = stock_list['code'].tolist()
            self.cache_manager.save_cache(cache_path, codes)
            return codes
        except Exception as e:
            print(f"Error fetching stock codes: {e}")
            return []
    
    @retry_on_failure(max_retries=5, delay=5)
    def get_stock_indicators(self, symbol: str, force_refresh: bool = False) -> Optional[Dict[str, Any]]:
        """
        Get technical indicators for a stock
        
        Args:
            symbol: Stock symbol to fetch indicators for
            force_refresh: Whether to force refresh the cache
            
        Returns:
            Dictionary with stock technical indicators data
        """
        cache_path = self.cache_manager.get_cache_path('indicators', symbol, stock_code=symbol)
        cached_data = self.cache_manager.load_cache(cache_path, cache_time=3600, force_refresh=force_refresh)
        
        if cached_data is not None:
            return cached_data
        
        # Primary method
        try:
            logging.info(f"Fetching technical indicators for {symbol} using stock_a_indicator_lg...")
            indicators_df = ak.stock_a_indicator_lg(symbol=symbol)
            
            if indicators_df is not None and not indicators_df.empty:
                # Get only the last row as a dictionary for stock_a_indicator_lg
                result_dict = indicators_df.iloc[-1].to_dict()
                # Add metadata to identify the source
                result_dict['_source'] = 'stock_a_indicator_lg'
                self.cache_manager.save_cache(cache_path, result_dict)
                logging.info(f"✅ Successfully fetched indicators for {symbol} (last row only)")
                return result_dict
            else:
                logging.warning(f"No indicator data returned for {symbol} from primary API, trying fallback...")
        except Exception as e:
            logging.warning(f"⚠️ Primary indicator API failed for {symbol}: {e}. Trying fallback...")
        
        # First fallback method
        try:
            logging.info(f"Attempting fallback with stock_individual_spot_xq for {symbol}...")
            
            # Use the new exchange recognition method
            adjusted_symbol = self._get_prefixed_symbol(symbol)
            
            fallback_df = ak.stock_individual_spot_xq(symbol=adjusted_symbol)
            
            if fallback_df is not None and not fallback_df.empty:
                # Convert the DataFrame to a dictionary using item-value pairs
                result_dict = {entry['item']: entry['value'] for _, entry in fallback_df.iterrows()}
                
                # Add duplicate 股息率 field if 股息率(TTM) exists
                if '股息率(TTM)' in result_dict:
                    result_dict['dv_ratio'] = result_dict['股息率(TTM)']
                
                # Add metadata to identify the source
                result_dict['_source'] = 'stock_individual_spot_xq'
                self.cache_manager.save_cache(cache_path, result_dict)
                logging.info(f"✅ Successfully fetched indicators using fallback API for {symbol}")
                return result_dict
            else:
                logging.warning(f"No indicator data returned from fallback API for {symbol}")
        except Exception as e:
            logging.warning(f"⚠️ First fallback API failed for {symbol}: {e}. Trying second fallback...")
        
        # Second fallback method using adata for dividend information
        try:
            logging.info(f"Attempting second fallback with adata.stock.market.get_dividend for {symbol}...")
            
            # Get dividend data
            dividend_df = adata.stock.market.get_dividend(stock_code=symbol)
            
            if dividend_df is not None and not dividend_df.empty:
                # Get the latest dividend information (first row)
                latest_dividend = dividend_df.iloc[0]
                
                # Extract dividend plan information (format like "10股派2.85元")
                dividend_plan = latest_dividend['dividend_plan']
                
                # Parse the dividend plan to extract dividend per share
                import re
                match = re.search(r'(\d+)股派([\d\.]+)元', dividend_plan)
                if match:
                    shares = float(match.group(1))
                    dividend_amount = float(match.group(2))
                    
                    # Get stock price information to calculate dividend yield
                    try:
                        # Use HistoricalFetcher to get the price on ex-dividend date
                        from .historical_fetcher import HistoricalFetcher
                        historical_fetcher = HistoricalFetcher(self.cache_manager, self.max_retries, self.retry_delay)
                        
                        # Get ex_dividend_date from the data
                        ex_dividend_date = latest_dividend['ex_dividend_date']
                        
                        # Get the historical price data for this date
                        # Fix: Use get_historical_data instead of get_daily_data
                        hist_data = historical_fetcher.get_historical_data(symbol=symbol, 
                                                                           start_date=ex_dividend_date, 
                                                                           end_date=ex_dividend_date)
                        
                        historical_price = None
                        if hist_data is not None and not hist_data.empty:
                            # Get the closing price on ex-dividend date
                            price_column = '收盘' if '收盘' in hist_data.columns else 'close'
                            if price_column in hist_data.columns:
                                historical_price = hist_data.iloc[0][price_column]
                        
                        if historical_price is not None and historical_price > 0:
                            # Calculate dividend yield based on price at ex-dividend date
                            dv_ratio = (dividend_amount / shares) / historical_price
                            
                            # Prepare result dictionary
                            result_dict = {
                                'dv_ratio': dv_ratio,
                                'dividend_amount': dividend_amount,
                                'shares': shares,
                                'dividend_plan': dividend_plan,
                                'report_date': str(latest_dividend['report_date']),
                                'ex_dividend_date': str(ex_dividend_date),
                                'historical_price': historical_price,
                                '_source': 'adata_dividend'
                            }
                            
                            self.cache_manager.save_cache(cache_path, result_dict)
                            logging.info(f"✅ Successfully calculated dividend yield using historical price data for {symbol}")
                            return result_dict
                    except Exception as e:
                        logging.warning(f"Failed to calculate dividend yield using historical price data: {e}")
            
            logging.warning(f"No usable dividend data returned from adata API for {symbol}")
            # Create an empty dictionary to cache so we don't try again
            empty_result = {'股息率': 0.0, '_source': 'empty_fallback'}
            self.cache_manager.save_cache(cache_path, empty_result)
            return empty_result
                
        except Exception as e:
            logging.error(f"❌ All indicator APIs failed for {symbol}: {e}")
            # Create an empty dictionary to cache so we don't try again
            empty_result = {'股息率': 0.0, '_source': 'error_fallback'}
            self.cache_manager.save_cache(cache_path, empty_result)
            return empty_result
    
    def _get_prefixed_symbol(self, symbol: str) -> str:
        """
        Convert a raw stock code to prefixed format (SH/SZ/BJ) based on code patterns
        
        Args:
            symbol: Raw stock code (e.g., '600000')
            
        Returns:
            Prefixed stock code (e.g., 'SH600000')
        """
        # Shanghai Stock Exchange
        if (symbol.startswith(('600', '601', '603', '605')) or  # Main board
            symbol.startswith('688') or                         # Sci-tech innovation board
            symbol.startswith('900') or                         # B shares
            symbol.startswith('5') or                           # Fund/Rights issue
            symbol.startswith('0') and len(symbol) == 6):       # Indices
            return f"SH{symbol}"
        
        # Shenzhen Stock Exchange
        elif (symbol.startswith(('000', '001', '002')) or       # Main board
             symbol.startswith(('300', '301')) or               # Innovation (ChiNext)
             symbol.startswith('200') or                        # B shares
             symbol.startswith('1') and len(symbol) == 6):      # Fund/Bond
            return f"SZ{symbol}"
        
        # Beijing Stock Exchange
        elif symbol.startswith(('83', '87', '88', '889', '82')):
            return f"BJ{symbol}"
        
        # Special cases
        elif (symbol.startswith(('730', '732', '700', '080', '580', '031'))):
            # For application, rights, etc., use Shenzhen prefix as default
            # You may need to refine this logic based on more specific rules
            if symbol.startswith(('730', '732', '700', '580')) and len(symbol) == 6:
                return f"SH{symbol}"  # These are typically Shanghai exchange special codes
            else:
                return f"SZ{symbol}"  # Default to Shenzhen for others
        
        # If no pattern matched, return as-is
        return symbol
