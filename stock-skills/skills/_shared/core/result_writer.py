import os
import csv
from typing import List, Dict, Any

class ResultWriter:
    """Class responsible for writing evaluation results to files."""
    def __init__(self, base_path: str = None):
        # Set the base directory
        root_dir = base_path or os.getcwd()
        # Define the evaluation_results directory
        self.base_path = os.path.join(root_dir, "evaluation_results")
        
        # Create the directory if it doesn't exist
        if not os.path.exists(self.base_path):
            try:
                os.makedirs(self.base_path)
                print(f"Created evaluation results directory: {self.base_path}")
            except Exception as e:
                print(f"Error creating evaluation results directory: {e}")
                # Fallback to using the root directory if we can't create the subdirectory
                self.base_path = root_dir
        
    def create_result_file(self, filename: str, strategy_names: List[str]) -> str:
        """Create a new results file with headers."""
        csv_path = os.path.join(self.base_path, filename)
        with open(csv_path, 'w', newline='') as csvfile:
            writer = csv.writer(csvfile)
            header = ['Symbol', 'Name'] + strategy_names  # Added Name to header
            writer.writerow(header)
        return csv_path
    
    def append_results(self, results: Dict[str, Dict[str, Any]], filename: str, stock_names: Dict[str, str]) -> None:
        """Append results to an existing CSV file."""
        if not results:
            return
        csv_path = os.path.join(self.base_path, filename)
        file_exists = os.path.isfile(csv_path)
        # Get all strategy names from first result
        first_symbol = next(iter(results.keys()))
        strategies_in_result = list(results[first_symbol].keys())
        with open(csv_path, 'a', newline='') as csvfile:
            writer = csv.writer(csvfile)
            # Write header if it's a new file
            if not file_exists:
                header = ['Symbol', 'Name'] + strategies_in_result  # Added Name to header
                writer.writerow(header)
            # Write data rows
            for symbol, strategy_results in results.items():
                # Get stock name from the provided dictionary
                stock_name = stock_names.get(symbol, f"Unknown-{symbol}")            
                row = [symbol, stock_name]  # Added stock name to row
                for strategy in strategies_in_result:
                    signal = strategy_results.get(strategy, '')
                    row.append(signal)
                writer.writerow(row)
