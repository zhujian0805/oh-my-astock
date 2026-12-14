import requests
import json
import time
import re
from typing import Dict, Optional, List, Union
import urllib.parse
import pandas as pd
import logging
import concurrent.futures
import threading
from tqdm import tqdm

# Configure logger
logger = logging.getLogger(__name__)

# You might want to set a default level, but typically this would be configured externally
# Uncomment the following line if you want to set a default level in the module
# logging.basicConfig(level=logging.INFO, format='%(asctime)s - %(name)s - %(levelname)s - %(message)s')

class ChineseStockData:
    def __init__(self, stock_code: str = None):
        self.stock_code = stock_code
        self.headers = {
            'User-Agent': 'Mozilla/5.0 (Windows NT 10.0; Win64; x64) AppleWebKit/537.36 (KHTML, like Gecko) Chrome/120.0.0.0 Safari/537.36',
            'Accept': 'text/html,application/xhtml+xml,application/xml;q=0.9,image/webp,*/*;q=0.8',
            'Accept-Language': 'zh-CN,zh;q=0.9,en;q=0.8',
            'Accept-Encoding': 'gzip, deflate',
            'Connection': 'keep-alive',
            'Upgrade-Insecure-Requests': '1',
            'Referer': 'https://finance.sina.com.cn/'
        }
        self.session = requests.Session()
        self.session.headers.update(self.headers)
    
    def get_stock_data_sina_mobile(self, stock_code: str) -> Optional[Dict]:
        """
        Try Sina mobile API (less likely to be blocked)
        """
        try:
            # Format code for mobile API
            if stock_code.startswith('60') or stock_code.startswith('68'):
                market_code = f"sh{stock_code}"
            else:
                market_code = f"sz{stock_code}"
            
            url = f"https://m.stock.cn.sina.com/api/jsonp_v2.php/=/CN_MarketDataService.getKLineData?symbol={market_code}&scale=5&ma=no&datalen=1"
            
            response = self.session.get(url, timeout=15)
            if response.status_code == 200:
                content = response.text.strip()
                if content and not content.startswith('=('):
                    # Extract JSON from JSONP response
                    json_match = re.search(r'=\((.*)\)', content)
                    if json_match:
                        data = json.loads(json_match.group(1))
                        if data and len(data) > 0:
                            latest = data[0]
                            return {
                                'stock_code': stock_code,
                                'current_price': float(latest['close']),
                                'today_open': float(latest['open']),
                                'today_high': float(latest['high']),
                                'today_low': float(latest['low']),
                                'volume': int(latest['volume']),
                                'date': latest['day'],
                                'source': 'sina_mobile'
                            }
        except Exception as e:
            logger.error(f"Sina mobile API error: {e}")
        return None
    
    def get_stock_data_sina_https(self, stock_code: str) -> Optional[Dict]:
        """
        Try HTTPS version of Sina API
        """
        try:
            if stock_code.startswith('60') or stock_code.startswith('68'):
                formatted_code = f"sh{stock_code}"
            else:
                formatted_code = f"sz{stock_code}"
            
            url = f"https://hq.sinajs.cn/list={formatted_code}"
            
            response = self.session.get(url, timeout=15)
            if response.status_code == 200:
                content = response.text.strip()
                if content and '""' not in content:
                    # Parse standard Sina format
                    data_part = content.split('="')[1].split('";')[0]
                    fields = data_part.split(',')
                    
                    if len(fields) >= 32:
                        stock_data = {
                            'stock_code': stock_code,
                            'stock_name': fields[0],
                            'today_open': float(fields[1]) if fields[1] else 0,
                            'yesterday_close': float(fields[2]) if fields[2] else 0,
                            'current_price': float(fields[3]) if fields[3] else 0,
                            'today_high': float(fields[4]) if fields[4] else 0,
                            'today_low': float(fields[5]) if fields[5] else 0,
                            'volume': int(fields[8]) if fields[8] else 0,
                            'turnover': float(fields[9]) if fields[9] else 0,
                            'date': fields[30],
                            'time': fields[31],
                            'source': 'sina_https'
                        }
                        
                        if stock_data['yesterday_close'] > 0:
                            stock_data['change'] = stock_data['current_price'] - stock_data['yesterday_close']
                            stock_data['change_percent'] = (stock_data['change'] / stock_data['yesterday_close']) * 100
                        
                        return stock_data
        except Exception as e:
            logger.error(f"Sina HTTPS API error: {e}")
        return None
    
    def get_stock_data_eastmoney(self, stock_code: str) -> Optional[Dict]:
        """
        Try East Money API (东方财富)
        """
        try:
            # East Money format: 0.600938 for SH, 1.000001 for SZ
            if stock_code.startswith('60') or stock_code.startswith('68'):
                em_code = f"0.{stock_code}"
            else:
                em_code = f"1.{stock_code}"
            
            url = f"http://push2.eastmoney.com/api/qt/stock/get?ut=fa5fd1943c7b386f172d6893dbfba10b&invt=2&fltt=2&fields=f43,f57,f58,f169,f170,f46,f60,f44,f45,f47,f48,f168,f116,f117,f162&secid={em_code}"
            
            response = self.session.get(url, timeout=15)
            if response.status_code == 200:
                data = response.json()
                if data.get('data') and data['data'].get('f43'):
                    info = data['data']
                    return {
                        'stock_code': stock_code,
                        'stock_name': info.get('f58', ''),
                        'current_price': info.get('f43', 0) / 100.0,  # East Money uses cents
                        'change': info.get('f169', 0) / 100.0,
                        'change_percent': info.get('f170', 0) / 100.0,
                        'today_open': info.get('f46', 0) / 100.0,
                        'today_high': info.get('f44', 0) / 100.0,
                        'today_low': info.get('f45', 0) / 100.0,
                        'yesterday_close': info.get('f60', 0) / 100.0,
                        'volume': info.get('f47', 0),
                        'turnover': info.get('f48', 0),
                        'source': 'eastmoney'
                    }
        except Exception as e:
            logger.error(f"East Money API error: {e}")
        return None
    
    def get_stock_data_tencent(self, stock_code: str) -> Optional[Dict]:
        """
        Try Tencent API
        """
        try:
            if stock_code.startswith('60') or stock_code.startswith('68'):
                formatted_code = f"sh{stock_code}"
            else:
                formatted_code = f"sz{stock_code}"
            
            url = f"http://qt.gtimg.cn/q={formatted_code}"
            
            response = self.session.get(url, timeout=15)
            if response.status_code == 200:
                content = response.text.strip()
                if content and '""' not in content:
                    # Parse Tencent format: v_sh600938="51~name~code~price~change~changepct~..."
                    match = re.search(r'"([^"]+)"', content)
                    if match:
                        data_str = match.group(1)
                        fields = data_str.split('~')
                        
                        if len(fields) > 10:
                            return {
                                'stock_code': stock_code,
                                'stock_name': fields[1],
                                'current_price': float(fields[3]) if fields[3] else 0,
                                'change': float(fields[4]) if fields[4] else 0,
                                'change_percent': float(fields[5]) if fields[5] else 0,
                                'volume': int(fields[6]) if fields[6] else 0,
                                'turnover': float(fields[7]) if fields[7] else 0,
                                'today_open': float(fields[5]) if len(fields) > 5 and fields[5] else 0,
                                'yesterday_close': float(fields[4]) if len(fields) > 4 and fields[4] else 0,
                                'source': 'tencent'
                            }
        except Exception as e:
            logger.error(f"Tencent API error: {e}")
        return None
    
    def get_stock_data_netease_new(self, stock_code: str) -> Optional[Dict]:
        """
        Try NetEase with different endpoint
        """
        try:
            if stock_code.startswith('60') or stock_code.startswith('68'):
                formatted_code = f"0{stock_code}"
            else:
                formatted_code = f"1{stock_code}"
            
            url = f"https://api.money.126.net/data/feed/{formatted_code}.html?callback=refreshPrice"
            
            response = self.session.get(url, timeout=15)
            if response.status_code == 200:
                content = response.text.strip()
                if content.startswith('refreshPrice('):
                    json_str = content[13:-1]  # Remove callback wrapper
                    data = json.loads(json_str)
                    
                    if formatted_code in data:
                        stock_info = data[formatted_code]
                        return {
                            'stock_code': stock_code,
                            'stock_name': stock_info.get('name', ''),
                            'current_price': float(stock_info.get('price', 0)),
                            'change': float(stock_info.get('updown', 0)),
                            'change_percent': float(stock_info.get('percent', 0)),
                            'today_open': float(stock_info.get('open', 0)),
                            'today_high': float(stock_info.get('high', 0)),
                            'today_low': float(stock_info.get('low', 0)),
                            'yesterday_close': float(stock_info.get('yestclose', 0)),
                            'volume': int(stock_info.get('volume', 0)),
                            'turnover': float(stock_info.get('turnover', 0)),
                            'source': 'netease_new'
                        }
        except Exception as e:
            logger.error(f"NetEase new API error: {e}")
        return None
    
    def get_stock_data_all_providers(self, stock_code: str = None) -> Dict[str, Optional[Dict]]:
        """
        Get stock data from ALL providers and return a dictionary with results from each
        Useful for comparing data across providers or checking which ones are working
        
        Returns:
            Dict with provider names as keys and their data (or None if failed) as values
        """
        code = stock_code or self.stock_code
        if not code:
            raise ValueError("No stock code provided. Either pass stock_code parameter or initialize class with stock_code.")
        
        logger.info(f"Fetching data from ALL providers for stock code: {code}")
        
        # Dictionary of all provider methods
        providers = {
            "eastmoney": self.get_stock_data_eastmoney,
            "sina_https": self.get_stock_data_sina_https,
            "tencent": self.get_stock_data_tencent,
            "netease_new": self.get_stock_data_netease_new,
            "sina_mobile": self.get_stock_data_sina_mobile,
        }
        
        results = {}
        
        for provider_name, method in providers.items():
            try:
                logger.info(f"Trying {provider_name}...")
                data = method(code)
                if data and data.get('current_price', 0) > 0:
                    results[provider_name] = data
                    logger.info(f"✓ {provider_name}: ¥{data.get('current_price', 0):.2f}")
                else:
                    results[provider_name] = None
                    logger.warning(f"✗ {provider_name}: No valid data")
            except Exception as e:
                results[provider_name] = None
                logger.error(f"✗ {provider_name}: Error - {e}")
        
        # Summary
        working_providers = [name for name, data in results.items() if data is not None]
        logger.info(f"\nSummary: {len(working_providers)}/{len(providers)} providers working")
        if working_providers:
            logger.info(f"Working providers: {', '.join(working_providers)}")
        
        return results
    
    def get_best_stock_data(self, stock_code: str = None) -> Optional[Dict]:
        """
        Get stock data from all providers and return the 'best' one based on data completeness
        Priority: Most complete data > Most recent timestamp > Fallback order
        """
        code = stock_code or self.stock_code
        if not code:
            raise ValueError("No stock code provided. Either pass stock_code parameter or initialize class with stock_code.")
        
        all_data = self.get_stock_data_all_providers(code)
        valid_data = {name: data for name, data in all_data.items() if data is not None}
        
        if not valid_data:
            return None
        
        # Score each data source based on completeness
        def score_data(data):
            score = 0
            fields_to_check = ['current_price', 'stock_name', 'change', 'change_percent', 
                             'today_open', 'today_high', 'today_low', 'volume', 'turnover']
            
            for field in fields_to_check:
                if data.get(field) and data[field] != 0:
                    score += 1
            
            # Bonus points for having time/date info
            if data.get('time') or data.get('date'):
                score += 2
                
            return score
        
        # Find the data source with the highest score
        best_provider = max(valid_data.keys(), key=lambda x: score_data(valid_data[x]))
        best_data = valid_data[best_provider]
        
        logger.info(f"\nBest data source: {best_provider} (completeness score: {score_data(best_data)}/11)")
        
        return best_data
    
    def compare_providers(self, stock_code: str = None) -> str:
        """
        Compare data from all providers and return a formatted comparison table
        """
        code = stock_code or self.stock_code
        if not code:
            raise ValueError("No stock code provided. Either pass stock_code parameter or initialize class with stock_code.")
        
        all_data = self.get_stock_data_all_providers(code)
        
        comparison = f"\nProvider Comparison for Stock {code}:\n"
        comparison += "=" * 60 + "\n"
        comparison += f"{'Provider':<15} {'Price':<10} {'Change%':<10} {'Volume':<15} {'Status'}\n"
        comparison += "-" * 60 + "\n"
        
        for provider, data in all_data.items():
            if data:
                price = f"¥{data.get('current_price', 0):.2f}"
                change_pct = f"{data.get('change_percent', 0):+.2f}%"
                volume = f"{data.get('volume', 0):,}"
                status = "✓ Working"
            else:
                price = "N/A"
                change_pct = "N/A"
                volume = "N/A"
                status = "✗ Failed"
            
            comparison += f"{provider:<15} {price:<10} {change_pct:<10} {volume:<15} {status}\n"
        
        return comparison
    def get_stock_data(self, stock_code: str = None) -> Optional[Dict]:
        """
        Get stock data with multiple fallback mechanisms (original method)
        Order of preference: EastMoney -> Sina HTTPS -> Tencent -> NetEase -> Sina Mobile
        """
        # Use provided stock_code or fall back to instance stock_code
        code = stock_code or self.stock_code
        if not code:
            raise ValueError("No stock code provided. Either pass stock_code parameter or initialize class with stock_code.")
        
        logger.info(f"Fetching data for stock code: {code}")
        
        # List of methods to try in order
        methods = [
            ("East Money", self.get_stock_data_eastmoney),
            ("Sina HTTPS", self.get_stock_data_sina_https),
            ("Tencent", self.get_stock_data_tencent),
            ("NetEase New", self.get_stock_data_netease_new),
            ("Sina Mobile", self.get_stock_data_sina_mobile),
        ]
        
        for name, method in methods:
            try:
                logger.info(f"Trying {name} API...")
                data = method(code)
                if data and data.get('current_price', 0) > 0:
                    logger.info(f"✓ Successfully retrieved from {name}")
                    return data
                else:
                    logger.warning(f"✗ {name} returned no valid data")
            except Exception as e:
                logger.error(f"✗ {name} failed: {e}")
        
        logger.error("✗ All APIs failed")
        return None
    
    def get_current_data(self) -> Optional[Dict]:
        """
        Convenience method to get current stock data using the instance's stock_code
        """
        if not self.stock_code:
            raise ValueError("No stock code set. Initialize class with stock_code or use get_stock_data(stock_code)")
        return self.get_stock_data()
    
    def update_stock_code(self, stock_code: str):
        """
        Update the stock code for this instance
        """
        self.stock_code = stock_code
    
    def get_formatted_data(self, stock_code: str = None) -> str:
        """
        Get formatted stock data string
        """
        data = self.get_stock_data(stock_code)
        return self.format_stock_data(data)
    
    def format_stock_data(self, data: Dict) -> str:
        """Format stock data for display"""
        if not data:
            return "No data available"
        
        change = data.get('change', 0)
        change_pct = data.get('change_percent', 0)
        change_symbol = "+" if change >= 0 else ""
        
        return f"""
Stock Information:
==================
Code: {data['stock_code']}
Name: {data.get('stock_name', 'N/A')}
Current Price: ¥{data.get('current_price', 0):.2f}
Change: {change_symbol}{change:.2f} ({change_pct:+.2f}%)
Today's Open: ¥{data.get('today_open', 0):.2f}
Yesterday's Close: ¥{data.get('yesterday_close', 0):.2f}
Today's High: ¥{data.get('today_high', 0):.2f}
Today's Low: ¥{data.get('today_low', 0):.2f}
Volume: {data.get('volume', 0):,} shares
Turnover: ¥{data.get('turnover', 0):,.2f}
Last Updated: {data.get('date', '')} {data.get('time', '')}
Data Source: {data.get('source', 'unknown')}
        """
        """Format stock data for display"""
        if not data:
            return "No data available"
        
        change = data.get('change', 0)
        change_pct = data.get('change_percent', 0)
        change_symbol = "+" if change >= 0 else ""
        
        return f"""
Stock Information:
==================
Code: {data['stock_code']}
Name: {data.get('stock_name', 'N/A')}
Current Price: ¥{data.get('current_price', 0):.2f}
Change: {change_symbol}{change:.2f} ({change_pct:+.2f}%)
Today's Open: ¥{data.get('today_open', 0):.2f}
Yesterday's Close: ¥{data.get('yesterday_close', 0):.2f}
Today's High: ¥{data.get('today_high', 0):.2f}
Today's Low: ¥{data.get('today_low', 0):.2f}
Volume: {data.get('volume', 0):,} shares
Turnover: ¥{data.get('turnover', 0):,.2f}
Last Updated: {data.get('date', '')} {data.get('time', '')}
Data Source: {data.get('source', 'unknown')}
        """
def get_china_stock_data(symbol: Optional[str] = None, stock_fetcher = None, max_workers: int = 10) -> pd.DataFrame:
    """
    Helper function to get stock data from ChineseStockData class and convert to pandas DataFrame
    
    Args:
        symbol: Specific stock symbol to fetch, or None for all stocks
        stock_fetcher: Optional StockFetcher instance to use for getting all stock codes
        max_workers: Maximum number of threads to use for parallel fetching
    
    Returns:
        DataFrame with stock data formatted for compatibility with RealtimeFetcher
    """
    logger.debug(f"get_china_stock_data called with symbol={symbol}, stock_fetcher={stock_fetcher is not None}")
    
    # Import StockFetcher here to avoid circular imports
    if stock_fetcher is None:
        try:
            logger.debug("No stock_fetcher provided, attempting to import StockFetcher")
            from lib.stock_fetcher import StockFetcher
            stock_fetcher = StockFetcher()
            logger.debug("Successfully created StockFetcher instance")
        except ImportError as e:
            logger.error(f"Failed to import StockFetcher: {e}")
            logger.warning("StockFetcher not available, using default stock list")
    
    fetcher = ChineseStockData(stock_code=symbol)
    logger.debug(f"Created ChineseStockData instance with stock_code={symbol}")
    
    results = []
    # Create a lock for thread-safe operations on the results list
    results_lock = threading.Lock()
    # For tracking total successful fetches across threads
    successful_fetches = [0]
    
    # Worker function to fetch data for a single stock code
    def fetch_stock_data(code_index_tuple):
        i, code = code_index_tuple
        try:
            data = fetcher.get_stock_data(code)
            
            # Thread-safe update of results
            if data:
                with results_lock:
                    results.append(data)
                    successful_fetches[0] += 1
                    
                    # Log progress periodically
                    if successful_fetches[0] % 5 == 0:
                        logger.debug(f"Successfully fetched {successful_fetches[0]} stocks so far")
            
            return True
        except Exception as e:
            logger.error(f"Error getting data for {code}: {e}")
            return False
    
    # If symbol is provided, get data for that symbol
    if symbol is not None:
        logger.info(f"Fetching data for specific symbol: {symbol}")
        data = fetcher.get_stock_data(symbol)
        if data:
            logger.info(f"Successfully fetched data for {symbol}")
            results.append(data)
        else:
            logger.warning(f"Failed to fetch data for {symbol}")
    else:
        # Get all stock codes dynamically instead of using a hardcoded list
        if stock_fetcher:
            try:
                logger.debug("Attempting to get all stock codes from StockFetcher")
                all_stock_codes = stock_fetcher.get_all_stock_codes(force_refresh=False)
                logger.info(f"Retrieved {len(all_stock_codes)} stock codes")
                logger.info(f"Fetching data for {len(all_stock_codes)} stocks using {max_workers} threads...")
                
                # You might want to limit the number of stocks for performance reasons
                # all_stock_codes = all_stock_codes[:20]  # Uncomment to limit
                
                # Multi-threaded execution
                with concurrent.futures.ThreadPoolExecutor(max_workers=max_workers) as executor:
                    # Submit all tasks and create a map of future to index
                    futures = {executor.submit(fetch_stock_data, (i, code)): i 
                              for i, code in enumerate(all_stock_codes)}
                    
                    # Process results as they complete
                    for i, future in enumerate(concurrent.futures.as_completed(futures)):
                        if i % 10 == 0:
                            # Log progress based on completed futures
                            completion_percentage = (i / len(all_stock_codes)) * 100
                            logger.debug(f"Progress: {i}/{len(all_stock_codes)} tasks completed ({completion_percentage:.1f}%)")
                
                logger.info(f"Completed processing all stocks. Successfully fetched {successful_fetches[0]}/{len(all_stock_codes)}")
            except Exception as e:
                logger.error(f"Error retrieving stock codes: {str(e)}")
                # Fall back to default list if getting all codes fails
                default_stocks = ["000001", "600519", "601398", "000858", "600036", "601318"]
                logger.warning(f"Falling back to default list of {len(default_stocks)} stocks")
                for code in default_stocks:
                    try:
                        logger.debug(f"Fetching default stock {code}")
                        data = fetcher.get_stock_data(code)
                        if data:
                            results.append(data)
                    except Exception as e:
                        logger.error(f"Error getting data for {code}: {e}")
        else:
            # Fall back to default list if no stock_fetcher is provided
            default_stocks = ["000001", "600519", "601398", "000858", "600036", "601318"]
            logger.warning(f"No StockFetcher available. Using default list of {len(default_stocks)} stocks")
            for code in default_stocks:
                try:
                    logger.debug(f"Fetching default stock {code}")
                    data = fetcher.get_stock_data(code)
                    if data:
                        results.append(data)
                    else:
                        logger.warning(f"Failed to get data for default stock {code}")
                except Exception as e:
                    logger.error(f"Error getting data for {code}: {e}")
    
    # Convert to DataFrame if we have results
    if results:
        logger.debug(f"Creating DataFrame from {len(results)} stock results")
        df = pd.DataFrame(results)
        
        # Rename columns to match expected format in RealtimeFetcher
        column_mapping = {
            'stock_code': 'code',
            'stock_name': 'name',
            'current_price': 'price',
            'change': 'change',
            'change_percent': 'change_pct'
        }
        
        logger.debug(f"Renaming columns: {column_mapping}")
        # Apply column renaming
        df = df.rename(columns=column_mapping)
        logger.debug(f"DataFrame shape: {df.shape}, columns: {df.columns.tolist()}")
        return df
    
    # Return empty DataFrame if no results
    logger.warning("No results found, returning empty DataFrame")
    return pd.DataFrame()

# Usage examples
if __name__ == "__main__":
    print("=== Example 1: Initialize with stock code ===")
    # Initialize with stock code 600938 (中国海防)
    fetcher = ChineseStockData("600938")
    
    try:
        # Get data using instance's stock code
        stock_data = fetcher.get_current_data()
        
        if stock_data:
            print(fetcher.format_stock_data(stock_data))
            print(f"\nQuick Summary:")
            print(f"Current Price: ¥{stock_data.get('current_price', 0):.2f}")
            print(f"Change: {stock_data.get('change', 0):+.2f} ({stock_data.get('change_percent', 0):+.2f}%)")
        else:
            print("Failed to retrieve stock data")
            
    except Exception as e:
        print(f"Error: {e}")
    
    print("\n" + "="*50)
    print("=== Example 2: Initialize without stock code ===")
    # Initialize without stock code
    fetcher2 = ChineseStockData()
    
    try:
        # Get data by passing stock code to method
        stock_data = fetcher2.get_stock_data("000001")  # 平安银行
        
        if stock_data:
            print(fetcher2.format_stock_data(stock_data))
        else:
            print("Failed to retrieve stock data")
            
    except Exception as e:
        print(f"Error: {e}")
    
    print("\n" + "="*50)
    print("=== Example 3: Update stock code ===")
    # Update stock code and get formatted data directly
    fetcher.update_stock_code("002415")  # 海康威视
    
    try:
        formatted_data = fetcher.get_formatted_data()
        print(formatted_data)
    except Exception as e:
        print(f"Error: {e}")
    
    print("\n" + "="*50)
    print("=== Example 5: Get data from ALL providers ===")
    try:
        all_provider_data = fetcher.get_stock_data_all_providers("600938")
        
        # Show comparison table
        print(fetcher.compare_providers("600938"))
        
        # Show detailed data from working providers
        for provider, data in all_provider_data.items():
            if data:
                print(f"\n--- {provider.upper()} DATA ---")
                print(f"Price: ¥{data.get('current_price', 0):.2f}")
                print(f"Name: {data.get('stock_name', 'N/A')}")
                print(f"Change: {data.get('change_percent', 0):+.2f}%")
                
    except Exception as e:
        print(f"Error: {e}")
    
    print("\n" + "="*50)
    print("=== Example 6: Get BEST data (most complete) ===")
    try:
        best_data = fetcher.get_best_stock_data("000001")
        if best_data:
            print(fetcher.format_stock_data(best_data))
        else:
            print("No data available from any provider")
            
    except Exception as e:
        print(f"Error: {e}")
    print("\n" + "="*50)
    print("=== Example 4: Multiple stocks with same instance ===")
    # Use same instance for multiple stocks
    stock_codes = ["600036", "000002", "600519"]  # 招商银行, 万科A, 贵州茅台
    
    for code in stock_codes:
        try:
            print(f"\n--- Stock {code} ---")
            data = fetcher.get_stock_data(code)
            if data:
                print(f"{data.get('stock_name', 'N/A')}: ¥{data.get('current_price', 0):.2f} ({data.get('change_percent', 0):+.2f}%)")
            else:
                print(f"Failed to get data for {code}")
        except Exception as e:
            print(f"Error for {code}: {e}")

# Alternative usage patterns:
"""
# Pattern 1: Initialize with stock code
stock = ChineseStockData("600938")
data = stock.get_current_data()

# Pattern 2: Initialize without stock code, pass it later
stock = ChineseStockData()
data = stock.get_stock_data("600938")

# Pattern 3: Update stock code
stock.update_stock_code("000001")
data = stock.get_current_data()

# Pattern 4: Get formatted data directly
formatted = stock.get_formatted_data("600938")
print(formatted)

# Pattern 5: Get data from ALL providers
all_data = stock.get_stock_data_all_providers("600938")
print(stock.compare_providers("600938"))

# Pattern 6: Get the BEST data (most complete)
best_data = stock.get_best_stock_data("600938")
"""
