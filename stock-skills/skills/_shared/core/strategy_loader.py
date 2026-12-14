import os
import sys
import importlib
import logging
from typing import List, Tuple, Any

class StrategyLoader:
    """Class responsible for loading strategy classes dynamically."""
    
    def __init__(self, logger=None):
        self.strategy_dir = os.path.join(os.path.dirname(os.path.dirname(os.path.abspath(__file__))), 'strategy')
        self.logger = logger or logging.getLogger(__name__)
        
    def get_all_strategies(self):
        """Dynamically import and return all strategy classes from the strategy folder."""
        strategies = []
        
        # Ensure the strategy directory exists
        if not os.path.exists(self.strategy_dir):
            self.logger.error(f"Strategy directory not found: {self.strategy_dir}")
            print(f"Strategy directory not found: {self.strategy_dir}")
            return strategies
        
        # Get all Python files in the strategy directory
        strategy_files = [f[:-3] for f in os.listdir(self.strategy_dir) 
                         if f.endswith('.py') and not f.startswith('__')]
        
        self.logger.debug(f"Found {len(strategy_files)} strategy files: {strategy_files}")
        
        # Add the parent directory to sys.path to make imports work
        parent_dir = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
        if parent_dir not in sys.path:
            sys.path.insert(0, parent_dir)
        
        # Import each strategy
        for strategy_file in strategy_files:
            try:
                module_path = f"strategy.{strategy_file}"
                self.logger.debug(f"Attempting to import {module_path}")
                module = importlib.import_module(module_path)
                
                # Find classes in the module that contain "Strategy" in their name
                for attr_name in dir(module):
                    # Skip abstract base classes and classes named exactly "Strategy"
                    if (attr_name == "Strategy" or attr_name == "BaseStrategy"):
                        continue
                        
                    if "Strategy" in attr_name:
                        strategy_class = getattr(module, attr_name)
                        # Check if the class is instantiable (not abstract)
                        try:
                            # Try to get the apply_strategy method directly
                            if hasattr(strategy_class, 'apply_strategy'):
                                strategies.append((attr_name, strategy_class))
                                self.logger.info(f"Loaded strategy: {attr_name}")
                                print(f"Loaded strategy: {attr_name}")
                        except Exception as e:
                            self.logger.warning(f"Skipping abstract strategy class {attr_name}: {e}")
                            print(f"Skipping abstract strategy class {attr_name}: {e}")
            except Exception as e:
                self.logger.error(f"Error loading strategy {strategy_file}: {e}")
                print(f"Error loading strategy {strategy_file}: {e}")
        
        return strategies
    
    def list_strategies(self):
        """List all available strategies in a formatted way."""
        strategies = self.get_all_strategies()
        if not strategies:
            print("No strategies found. Please check the strategy folder.")
            return
        
        print(f"\nAvailable Strategies ({len(strategies)}):")
        print("-" * 60)
        for idx, (strategy_name, strategy_class) in enumerate(strategies, 1):
            description = "No description available"
            # Try to get description from the strategy class docstring
            if strategy_class.__doc__:
                description = strategy_class.__doc__.strip().split('\n')[0]
            print(f"{idx}. {strategy_name:<25} - {description}")
        print("-" * 60)
        print("To use specific strategies, use the --strategies option with a comma-separated list of names.")
        print("Example: --strategies RSIStrategy,MACDStrategy")
        
    def filter_strategies(self, strategies, selected_names):
        """Filter strategies based on user-selected names."""
        if not selected_names:
            return strategies
            
        # Convert to list if it's a comma-separated string
        if isinstance(selected_names, str):
            selected_names = [name.strip() for name in selected_names.split(',')]
            
        # Case-insensitive matching
        selected_names_lower = [name.lower() for name in selected_names]
        
        # Filter strategies
        filtered_strategies = []
        not_found = selected_names.copy()
        
        for strategy_name, strategy_class in strategies:
            if strategy_name.lower() in selected_names_lower:
                filtered_strategies.append((strategy_name, strategy_class))
                # Remove from not_found list (case-insensitive matching)
                for name in selected_names:
                    if name.lower() == strategy_name.lower():
                        not_found.remove(name)
                        break
                        
        # Warn about strategies that weren't found
        if not_found:
            print(f"Warning: The following strategies were not found: {', '.join(not_found)}")
            
        return filtered_strategies
