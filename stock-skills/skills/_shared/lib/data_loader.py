import pandas as pd

import pandas as pd

class StockDataLoader:
    """Responsible for loading and preprocessing stock data."""
    DEFAULT_FILE_PATH = "A_share_data.csv"
    
    def __init__(self, file_path: str = None):
        self.file_path = file_path if file_path else self.DEFAULT_FILE_PATH

    def load_data(self) -> pd.DataFrame:
        """Load stock data from the specified CSV file."""
        try:
            df = pd.read_csv(self.file_path, dtype={"股票代码": str})
            df["日期"] = pd.to_datetime(df["日期"])
            # Validate required columns
            required_columns = ['股票代码', '日期', '涨跌幅']  # Add other required columns as necessary
            for col in required_columns:
                if col not in df.columns:
                    raise ValueError(f"Missing required column: {col}")
            return df.sort_values(by=["股票代码", "日期"])
        except FileNotFoundError:
            raise FileNotFoundError(f"File not found: {self.file_path}")
        except pd.errors.EmptyDataError:
            raise ValueError("No data found in the file.")
        except Exception as e:
            raise RuntimeError(f"An error occurred while loading data: {e}")
