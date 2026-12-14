from typing import List
import pandas as pd
from .stock_handler import StockDataHandler
import datetime

class StockDataProcessor:
    def __init__(self, handlers: List[StockDataHandler]):
        self.handlers = handlers

    def process_data(self, df: pd.DataFrame, print_data: bool = False) -> None:
        """Process the data frame using the registered handlers.
        
        Args:
            df: DataFrame to process.
            print_data: Whether to print the data (default: False).
        """
        if df is None or df.empty:
            raise ValueError("DataFrame is empty or None. Cannot process data.")

        timestamp = datetime.datetime.now().strftime("%Y-%m-%d")
        for handler in self.handlers:
            try:
                # Pass the print_data flag to each handler
                if hasattr(handler, 'handle_data_with_print'):
                    # Use the new method if available
                    handler.handle_data_with_print(df, timestamp, print_data)
                else:
                    # Fallback to the original method for backward compatibility
                    handler.handle_data(df, timestamp)
            except Exception as e:
                print(f"Error processing data with handler {handler.__class__.__name__}: {e}")
