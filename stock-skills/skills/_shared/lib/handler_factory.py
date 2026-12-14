from typing import List
from .stock_handler import StockDataHandler, ConsoleHandler, CSVHandler, WebHandler, YamlHandler

class HandlerFactory:
    @staticmethod
    def create_handlers(web: bool = False, csv: bool = False, yaml: bool = False, 
                       output_dir: str = '', prefix: str = '') -> List[StockDataHandler]:
        """Create a list of stock data handlers based on the specified options.
        
        Args:
            web: Whether to include WebHandler
            csv: Whether to include CSVHandler
            yaml: Whether to include YamlHandler
            output_dir: Directory for output files
            prefix: Prefix for output files
            
        Returns:
            List of stock data handlers
        """
        handlers = []
        if csv:
            handlers.append(CSVHandler(output_dir, prefix))
        if web:
            handlers.append(WebHandler(output_dir, prefix))
        if yaml:
            handlers.append(YamlHandler(output_dir, prefix))
        if not handlers:  # If no output format specified, add ConsoleHandler
            handlers.append(ConsoleHandler(output_dir, prefix))
        return handlers

    @classmethod
    def create_handler(cls, handler_type: str, output_dir: str, prefix: str = '') -> StockDataHandler:
        """Create a specific stock data handler based on the handler type."""
        handler_class = cls._handlers.get(handler_type.lower())
        if not handler_class:
            supported_types = ', '.join(cls._handlers.keys())
            raise ValueError(f"Unsupported handler type: {handler_type}. Supported types: {supported_types}")
        return handler_class(output_dir, prefix)
