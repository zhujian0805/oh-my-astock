import argparse

class CommandLineInterface:
    @staticmethod
    def parse_arguments():
        parser = argparse.ArgumentParser(description="Evaluate stocks using various strategies.")
        
        parser.add_argument("--stock", "-s", dest="stock_pattern", 
                            help="Specify stock code or pattern (e.g. \"600938\" for exact match or \"^60.*\" for codes starting with 60)")
        parser.add_argument("--workers", "-w", dest="workers", type=int, default=10,
                            help="Number of worker threads for parallel processing")
        parser.add_argument("--warm-cache", "-c", dest="warm_cache", action="store_true",  # Changed from -wc to -c
                            help="Pre-fetch and cache data for all selected stocks before evaluation")
        parser.add_argument("--force", "-f", dest="force", action="store_true",
                            help="Force refresh data (ignore cache)")
        parser.add_argument("--debug", "-d", dest="debug", action="store_true",
                            help="Enable debug logging (verbose output)")
        parser.add_argument("--print", "-p", dest="print", action="store_true",
                            help="Print evaluation results to console")
        parser.add_argument("--format", "-o", dest="format", choices=['table', 'yaml'], default='table',
                            help="Output format for console display (table or yaml)")
        parser.add_argument("--list-strategies", "-l", dest="list_strategies", action="store_true",  # Changed from -ls to -l
                            help="List all available strategies and exit")
        parser.add_argument("--strategies", "-S", dest="strategies",  # Changed from -st to -S
                            help="Comma-separated list of strategy names to run (if not specified, all strategies will be used)")
        parser.add_argument("--max-data-age", "-a", dest="max_data_age", type=int, default=3,  # Changed from -mda to -a
                            help="Maximum age of data in days (default: 3). Increase this value to allow older data.")
        parser.add_argument("--config", "-C", dest="config", type=str, default="config.yaml",
                            help="Path to the evaluation configuration file")
                            
        # Parse and return the arguments
        return parser.parse_args()
