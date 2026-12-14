from abc import ABC, abstractmethod
import pandas as pd
import webbrowser
import os
from typing import Optional, Dict, Type
import yaml  # Import for YAML support

class StockDataHandler(ABC):
    def __init__(self, output_dir: str, prefix: str = ''):
        self.output_dir = output_dir
        self.prefix = prefix

    @abstractmethod
    def handle_data(self, df: pd.DataFrame, timestamp: str) -> None:
        """Handle the data frame."""
        pass

    def handle_data_with_print(self, df: pd.DataFrame, timestamp: str, print_data: bool = False) -> None:
        """Handle the data frame with an option to print."""
        self.handle_data(df, timestamp)
        if print_data:
            print(f"\nProcessed data ({timestamp}):")
            print(df)

    def _create_date_dir(self, timestamp: str) -> str:
        """Create a directory for the given date."""
        date_dir = os.path.join(self.output_dir, '-'.join(timestamp.split('-')[0:3]))
        os.makedirs(date_dir, exist_ok=True)
        return date_dir

class ConsoleHandler(StockDataHandler):
    def handle_data(self, df: pd.DataFrame, timestamp: str) -> None:
        pd.set_option('display.unicode.east_asian_width', True)
        # print(df.to_string(index=False))

    def handle_data_with_print(self, df: pd.DataFrame, timestamp: str, print_data: bool = False) -> None:
        """Handle the data frame with an option to print"""
        if print_data:
            print(f"\nProcessed data ({timestamp}):")
            print(df)
        # Otherwise, don't print anything

class CSVHandler(StockDataHandler):
    def handle_data(self, df: pd.DataFrame, timestamp: str) -> None:
        csv_path = os.path.join(self.output_dir, f'{self.prefix}_data.csv')
        df.to_csv(csv_path, index=False, encoding='utf-8-sig')
        print(f"CSV file saved to: {csv_path}")

class WebHandler(StockDataHandler):
    def handle_data(self, df: pd.DataFrame, timestamp: str) -> None:
        html_path = os.path.join(self.output_dir, f'{self.prefix}_data.html')
        html_content = self._generate_html(df)
        with open(html_path, 'w', encoding='utf-8') as f:
            f.write(html_content)
        webbrowser.open('file://' + os.path.abspath(html_path))

    def _generate_html(self, df: pd.DataFrame) -> str:
        return f"""
        <html>
            <head>
                <title>Stock Data</title>
                <style>
                    table {{ border-collapse: collapse; width: 100%; }}
                    th, td {{ border: 1px solid black; padding: 8px; text-align: left; }}
                    th {{ background-color: #f2f2f2; }}
                </style>
            </head>
            <body>
                {df.to_html(index=False)}
            </body>
        </html>
        """

class YamlHandler(StockDataHandler):
    """Handler for YAML output"""
    def handle_data(self, df: pd.DataFrame, timestamp: str) -> None:
        """Save data as YAML file and display to console.
        
        Args:
            df: DataFrame to save
            timestamp: Timestamp for file naming
        """
        # Convert DataFrame to a format suitable for YAML
        data = df.to_dict(orient='records')
        
        # Save to file
        yaml_path = os.path.join(self.output_dir, f'{self.prefix}_data.yaml')
        with open(yaml_path, 'w', encoding='utf-8') as f:
            yaml.dump(data, f, sort_keys=False, default_flow_style=False,
                     allow_unicode=True, encoding='utf-8')
        
        print(f"YAML file saved to: {yaml_path}")
        
        # Display to console
        print("\nYAML Output:")
        print(yaml.dump(data[:10], sort_keys=False, default_flow_style=False,
                      allow_unicode=True, width=120, indent=2))
        if len(data) > 10:
            print(f"\n... (showing 10 of {len(data)} records)")

class HandlerFactory:
    _handlers: Dict[str, Type[StockDataHandler]] = {
        'console': ConsoleHandler,
        'csv': CSVHandler,
        'web': WebHandler,
        'yaml': YamlHandler
    }

    @classmethod
    def create_handler(cls, handler_type: str, output_dir: str, prefix: str = '') -> StockDataHandler:
        handler_class = cls._handlers.get(handler_type.lower())
        if not handler_class:
            raise ValueError(f"Unsupported handler type: {handler_type}")
        return handler_class(output_dir, prefix)
