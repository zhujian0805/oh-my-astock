#!/usr/bin/env python3
import os as _os, sys as _sys
_sys.path.insert(0, _os.path.join(_os.path.dirname(_os.path.abspath(__file__)), "..", "_shared"))
import time
import yaml
import os.path
import inspect
import ssl

# Import from refactored modules
from core.logging_setup import setup_logging
from core.evaluator import StockEvaluator
from core.cli import CommandLineInterface

def load_config(config_path):
    """Load configuration from YAML file."""
    if not os.path.exists(config_path):
        return {"strategies": {"include": "all", "exclude": []}}
    
    with open(config_path, 'r') as file:
        return yaml.safe_load(file)

def configure_tls():
    """Use the system trust store unless a Requests CA bundle was specified."""
    # Requests otherwise uses certifi, which can omit locally trusted proxy CAs.
    # Preserve explicit Requests/curl overrides and keep TLS verification enabled.
    if not (os.environ.get('REQUESTS_CA_BUNDLE') or os.environ.get('CURL_CA_BUNDLE')):
        ca_file = ssl.get_default_verify_paths().cafile
        if ca_file:
            os.environ['REQUESTS_CA_BUNDLE'] = ca_file

def main():
    start_time = time.time()
    configure_tls()
    # Parse arguments first to get flags
    args = CommandLineInterface.parse_arguments()
    
    # Set up logging
    logger = setup_logging(args.debug)
    
    # Load configuration from specified config file, with fallback
    config_path = getattr(args, 'config', 'config.yaml')  # resolved against skills/_shared by ConfigManager
    config = load_config(config_path)
    strategy_config = config.get("strategies", {"include": "all", "exclude": []})
    
    # Create base parameters for the evaluator
    evaluator_kwargs = {
        'warm_cache': args.warm_cache, 
        'force_refresh': args.force, 
        'max_workers': args.workers,
        'debug': args.debug,
        'print_results': args.print,
        'max_data_age': args.max_data_age,
        'logger': logger,
        'include_strategies': strategy_config.get("include", "all"),
        'exclude_strategies': strategy_config.get("exclude", [])
    }
    
    # Add stock symbol if provided
    if hasattr(args, 'symbol') and args.symbol:
        evaluator_kwargs['symbol'] = args.symbol
    
    # Add output format if provided
    if hasattr(args, 'output') and args.output:
        evaluator_kwargs['output_format'] = args.output
    
    # Create and run the evaluator with config settings
    evaluator = StockEvaluator(**evaluator_kwargs)
    evaluator.run()
    
    # Print execution time
    elapsed_time = time.time() - start_time
    print(f"\nTotal execution time: {elapsed_time:.2f} seconds")

if __name__ == "__main__":
    main()
