"""Main class to coordinate the stock evaluation process."""

import logging
import concurrent.futures
from datetime import datetime
from typing import List, Dict, Any, Tuple, Optional, Union
import time
import re

# Import local modules
from .data_provider import StockDataProvider
from .strategy_loader import StrategyLoader
from .result_writer import ResultWriter
from .config_manager import ConfigManager
from .cli import CommandLineInterface
from .strategy_applier import StrategyApplier
from lib.output_formatter import display_table

class StockEvaluator:
    """Main class to coordinate the stock evaluation process."""
    def __init__(self, warm_cache=False, force_refresh=False, max_workers=None, debug=False, 
                 print_results=False, max_data_age=3, logger=None, 
                 include_strategies="all", exclude_strategies=None):
        # Set up logging
        self.logger = logger or logging.getLogger(__name__)
        self.logger.info("Initializing StockEvaluator")
        
        self.data_provider = StockDataProvider(force_refresh=force_refresh, warm_cache=warm_cache, 
                                              max_workers=max_workers, logger=self.logger, max_data_age=max_data_age)
        self.strategy_loader = StrategyLoader(logger=self.logger)
        self.result_writer = ResultWriter()
        self.config_manager = ConfigManager()
        self.cli = CommandLineInterface()
        self.strategy_applier = StrategyApplier(logger=self.logger)
        self.stock_names = {}  # Dictionary to store stock names
        self.force_refresh = force_refresh
        self.warm_cache = warm_cache
        self.max_workers = max_workers
        self.debug = debug
        self.print_results = print_results
        self.max_data_age = max_data_age
        
        # Store strategy filter settings from config
        self.include_strategies = include_strategies
        self.exclude_strategies = exclude_strategies or []
        
        self.logger.debug(f"StockEvaluator initialized with: warm_cache={warm_cache}, "
                         f"force_refresh={force_refresh}, max_workers={max_workers}, "
                         f"debug={debug}, print_results={print_results}, max_data_age={max_data_age}, "
                         f"include_strategies={include_strategies}, exclude_strategies={exclude_strategies}")
    
    def load_stock_names(self, symbols: List[str]) -> Dict[str, str]:
        """Load all stock names at once using the efficient API call."""
        self.logger.info("Loading stock names for all symbols...")
        print("Loading stock names for all symbols...")
        # Get the full mapping of stock codes to names
        all_stock_names = self.data_provider.stock_fetcher.get_all_stock_names(force_refresh=self.force_refresh)
        # Filter to just the symbols we need and store in our local dictionary
        for symbol in symbols:
            if symbol in all_stock_names:
                self.stock_names[symbol] = all_stock_names[symbol]
            else:
                # For symbols not found in the map, use a fallback
                self.stock_names[symbol] = self.data_provider.stock_fetcher.get_stock_name(symbol)
        self.logger.info(f"Loaded {len(self.stock_names)} stock names")
        print(f"Loaded {len(self.stock_names)} stock names")
        return self.stock_names
    
    def evaluate_stock(self, symbol: str, date_ranges: List[Dict[str, str]], strategies: List[Tuple[str, Any]]) -> Tuple[bool, Dict[str, Any]]:
        """Evaluate a single stock with different strategies."""
        self.logger.info(f"\nEvaluating stock: {symbol}")
        print(f"\nEvaluating stock: {symbol}")
        success, stock_data = self.data_provider.get_stock_data(symbol, date_ranges)
        if not success:
            self.logger.warning(f"Skipping {symbol}: No recent data available")
            print(f"Skipping {symbol}: No recent data available")
            return False, {}
        if stock_data is not None:
            results = self.strategy_applier.apply_strategies(stock_data, strategies, symbol)
            return True, results
        return False, {}
        
    def evaluate_stocks_parallel(self, symbols: List[str], date_ranges: List[Dict[str, str]], 
                                 strategies: List[Tuple[str, Any]], max_workers: int = None) -> Dict[str, Dict[str, Any]]:
        """Evaluate multiple stocks in parallel and return combined results."""
        if max_workers is None:
            max_workers = self.config_manager.determine_workers(self.max_workers)
        results = {}
        processed_count = 0
        total_stocks = len(symbols)
        self.logger.info(f"Starting parallel evaluation with {max_workers} workers")
        print(f"Starting parallel evaluation with {max_workers} workers")
        
        with concurrent.futures.ThreadPoolExecutor(max_workers=max_workers) as executor:
            # Submit all tasks
            future_to_symbol = {
                executor.submit(self.evaluate_stock, symbol, date_ranges, strategies): symbol 
                for symbol in symbols
            }
            # Process results as they complete
            for future in concurrent.futures.as_completed(future_to_symbol):
                symbol = future_to_symbol[future]
                processed_count += 1
                try:
                    success, strategy_results = future.result()
                    if success:
                        results[symbol] = strategy_results
                    # Print progress
                    print(f"Progress: {processed_count}/{total_stocks} stocks evaluated ({processed_count/total_stocks*100:.2f}%)")
                except Exception as e:
                    self.logger.error(f"Error processing {symbol}: {str(e)}")
                    print(f"Error processing {symbol}: {str(e)}")
        return results
        
    def _sanitize_results(self, results: Dict[str, Dict[str, Any]]) -> Dict[str, Dict[str, Any]]:
        """Sanitize results by removing newlines from string values."""
        sanitized_results = {}
        for symbol, strategy_results in results.items():
            sanitized_results[symbol] = {}
            for strategy_name, result in strategy_results.items():
                if isinstance(result, str):
                    # Replace newlines with spaces
                    sanitized_results[symbol][strategy_name] = result.replace('\n', ' ').replace('\r', '')
                else:
                    sanitized_results[symbol][strategy_name] = result
        return sanitized_results
        
    def process_chunk(self, stock_codes_chunk: List[str], date_ranges: List[Dict[str, str]], 
                     strategies: List[Tuple[str, Any]], total_stocks: int, 
                     start_idx: int, result_file: str) -> Dict[str, Dict[str, Any]]:
        """Process a chunk of stock codes and save results to CSV."""
        # Use parallel processing for the chunk
        chunk_results = self.evaluate_stocks_parallel(stock_codes_chunk, date_ranges, strategies)
        # Sanitize results to ensure no newlines in fields
        sanitized_results = self._sanitize_results(chunk_results)
        # Append results to CSV
        self.result_writer.append_results(sanitized_results, result_file, self.stock_names)
        return chunk_results
    
    def print_results_to_console(self, results: Dict[str, Dict[str, Any]], strategy_names: List[str], format_type: str = 'table'):
        """Print evaluation results to the console in a formatted table or YAML."""
        if not results:
            print("\nNo results to display.")
            return
        
        # Create headers for the table
        headers = ["Symbol", "Name"] + strategy_names
        
        # Create rows for the table
        rows = []
        for symbol in sorted(results.keys()):
            stock_name = self.stock_names.get(symbol, "Unknown")
            row = [symbol, stock_name]
            for strategy in strategy_names:
                row.append(results[symbol].get(strategy, "N/A"))
            rows.append(row)
        
        # Display table using the output_formatter with specified format
        display_table(rows, headers, title="EVALUATION RESULTS", format_type=format_type)
    
    def run(self):
        """Main method to run the evaluation process."""
        # Parse command line arguments
        args = self.cli.parse_arguments()
        
        # Handle strategy listing
        if args.list_strategies:
            self.strategy_loader.list_strategies()
            return
        
        # Set warm_cache flag from command line argument
        self.warm_cache = args.warm_cache
        self.data_provider.warm_cache = args.warm_cache
        
        # Set force_refresh flag from command line argument
        self.force_refresh = args.force
        self.data_provider.force_refresh = args.force
        
        # Set print_results flag from command line argument
        self.print_results = args.print
        
        # Set max_data_age from command line argument
        self.max_data_age = args.max_data_age
        self.data_provider.max_data_age = args.max_data_age
        
        self.logger.info(f"Starting evaluation run with warm_cache={self.warm_cache}, "
                        f"force_refresh={self.force_refresh}, debug={self.debug}, "
                        f"print_results={self.print_results}, max_data_age={self.max_data_age}")
        
        if self.print_results:
            self.logger.info("Console printing of results is enabled")
            print("Console printing of results is enabled")
        
        # Generate unique filename with timestamp
        timestamp = datetime.now().strftime("%Y%m%d_%H%M%S")
        result_file = f"stock_evaluation_{timestamp}.csv"
        print(f"Results will be saved to: {result_file}")
        
        # Load all available strategies
        all_strategies = self.strategy_loader.get_all_strategies()
        if not all_strategies:
            self.logger.warning("No strategies found. Please check the strategy folder.")
            print("No strategies found. Please check the strategy folder.")
            return
        
        # Apply strategy filtering based on configuration and command line arguments
        strategies = all_strategies
        
        # First filter by config include list
        if self.include_strategies != "all":
            include_list = self.include_strategies
            if isinstance(include_list, str):
                include_list = [s.strip() for s in include_list.split(',')]
            
            self.logger.info(f"Filtering strategies based on include list: {include_list}")
            print(f"Filtering strategies based on include list: {include_list}")
            strategies = [(name, cls) for name, cls in strategies if name in include_list]
        
        # Then filter out excluded strategies
        if self.exclude_strategies:
            exclude_list = self.exclude_strategies
            if isinstance(exclude_list, str):
                exclude_list = [s.strip() for s in exclude_list.split(',')]
            
            self.logger.info(f"Excluding strategies: {exclude_list}")
            print(f"Excluding strategies: {exclude_list}")
            strategies = [(name, cls) for name, cls in strategies if name not in exclude_list]
        
        # Finally, apply command line filter if specified
        if args.strategies:
            strategies = self.strategy_loader.filter_strategies(strategies, args.strategies)
            if not strategies:
                self.logger.warning("No matching strategies found after filtering. Exiting.")
                print("No matching strategies found after filtering. Exiting.")
                return
            self.logger.info(f"Running with selected strategies: {[s[0] for s in strategies]}")
            print(f"Running with selected strategies: {[s[0] for s in strategies]}")
        else:
            self.logger.info(f"Running with {len(strategies)} available strategies after filtering")
            print(f"Running with {len(strategies)} available strategies after filtering")
        
        if not strategies:
            self.logger.warning("No strategies available after applying filters. Exiting.")
            print("No strategies available after applying filters. Exiting.")
            return
        
        self.logger.info(f"Final strategy list: {[s[0] for s in strategies]}")
        print(f"Final strategy list: {[s[0] for s in strategies]}")
        
        # Explicit codes do not require a working full-market listing endpoint.
        stock_pattern = args.stock_pattern or ''
        explicit_codes = re.fullmatch(r'\s*[0-9]{6}(?:\s*[,|]\s*[0-9]{6})*\s*', stock_pattern)
        if explicit_codes:
            evaluation_symbols = list(dict.fromkeys(re.split(r'\s*[,|]\s*', stock_pattern.strip())))
            print(f"Using requested stock codes: {', '.join(evaluation_symbols)}")
        else:
            self.logger.info("Fetching all stock codes...")
            print("Fetching all stock codes...")
            all_symbols = self.data_provider.get_all_stock_codes()
            self.logger.info(f"Found {len(all_symbols)} stocks in database")
            print(f"Found {len(all_symbols)} stocks in database")
            evaluation_symbols = self.config_manager.filter_stocks(all_symbols, args.stock_pattern)
            if args.stock_pattern:
                print(f"Applied pattern '{args.stock_pattern}': filtered from {len(all_symbols)} to {len(evaluation_symbols)} stocks")
        if not evaluation_symbols:
            self.logger.warning("No stocks match the specified criteria. Exiting.")
            print("No stocks match the specified criteria. Exiting.")
            return
        
        # Warm cache if requested
        if self.warm_cache:
            self.logger.info("Starting cache warming process...")
            print("Starting cache warming process...")
            self.logger.info(f"Warming cache for {len(evaluation_symbols)} stocks...")
            warming_results = self.data_provider.warm_stock_cache(evaluation_symbols)
            # Report on warming results
            success_count = sum(1 for success in warming_results.values() if success)
            self.logger.info(f"Cache warming complete: {success_count}/{len(evaluation_symbols)} successful")
            print(f"Cache warming complete: {success_count}/{len(evaluation_symbols)} successful")
        
        if explicit_codes:
            for symbol in evaluation_symbols:
                info = self.data_provider.stock_fetcher.get_stock_info(symbol, force_refresh=self.force_refresh)
                self.stock_names[symbol] = (info or {}).get('股票简称', f'Unknown-{symbol}')
        else:
            self.load_stock_names(evaluation_symbols)
        
        # Get date ranges for evaluation
        date_ranges = self.config_manager.get_date_ranges()
        
        # Create result file with headers
        strategy_names = [s[0] for s in strategies]
        self.result_writer.create_result_file(result_file, strategy_names)
        
        # Determine number of workers for parallel processing
        num_workers = self.config_manager.determine_workers(args.workers)
        self.logger.info(f"Using {num_workers} workers for parallel processing")
        print(f"Using {num_workers} workers for parallel processing")
        
        # Process stocks in chunks for better memory management
        chunk_size = num_workers * 3  # Process multiple chunks in parallel
        total_chunks = (len(evaluation_symbols) + chunk_size - 1) // chunk_size
        self.logger.info(f"Processing {len(evaluation_symbols)} stocks in {total_chunks} chunks of {chunk_size}")
        print(f"Processing {len(evaluation_symbols)} stocks in {total_chunks} chunks of {chunk_size}")
        
        results = {}
        # Process each chunk
        for i in range(0, len(evaluation_symbols), chunk_size):
            chunk = evaluation_symbols[i:i+chunk_size]
            chunk_idx = i // chunk_size + 1
            self.logger.info(f"Processing chunk {chunk_idx}/{total_chunks}")
            print(f"Processing chunk {chunk_idx}/{total_chunks}")
            chunk_results = self.process_chunk(chunk, date_ranges, strategies, 
                                             len(evaluation_symbols), i+1, result_file)
            results.update(chunk_results)
            self.logger.info(f"Chunk {chunk_idx} completed. {len(results)} stocks processed so far.")
            print(f"Chunk {chunk_idx} completed. {len(results)} stocks processed so far.")
        
        # Print results to console if the flag is set, using the format type from args
        if self.print_results and results:
            self.logger.info(f"Printing results to console using format: {args.format}")
            self.print_results_to_console(results, strategy_names, format_type=args.format)
        
        # Get and display cache statistics
        cache_stats = self.data_provider.stock_fetcher.get_cache_status()
        self.logger.info("Cache usage statistics:")
        print("\nCache usage statistics:")
        print(f"  Hits: {cache_stats.get('hits', 0)}")
        print(f"  Misses: {cache_stats.get('misses', 0)}")
        print(f"  Partial hits: {cache_stats.get('partial_hits', 0)}")
        
        self.logger.info("Evaluation complete. All results saved to CSV files.")
        print(f"Evaluation complete. All results saved to CSV files.")
        print(f"Main results: {result_file}")
