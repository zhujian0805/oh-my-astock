"""
General purpose formatting utilities for stock data display.
Uses an object-oriented approach for better customization and reuse.
"""

import json
from datetime import datetime, date
import pandas as pd
from typing import List, Dict, Any, Optional, Union, Callable # Ensure Callable is imported
from tabulate import tabulate
import shutil  # For getting terminal size
import yaml  # Import for YAML formatting support

# Color constants
GREEN = '\033[92m'
RED = '\033[91m'
RESET = '\033[0m'
BOLD = '\033[1m'

class DateEncoder(json.JSONEncoder):
    def default(self, obj):
        if isinstance(obj, (date, datetime)):
            return obj.isoformat()  # Convert date to ISO format string
        return super().default(obj)

class ColorScheme:
    """Customizable color scheme for formatting"""
    def __init__(self, 
                 positive_color: str = RED, 
                 negative_color: str = GREEN, 
                 neutral_color: str = '',
                 emphasis: str = BOLD, 
                 reset: str = RESET):
        self.positive_color = positive_color
        self.negative_color = negative_color
        self.neutral_color = neutral_color
        self.emphasis = emphasis
        self.reset = reset

class FieldFormatter:
    """Configurable formatter for individual fields"""
    def __init__(self, 
                 name: str,
                 key: Union[str, Callable],
                 format_func: Optional[Callable] = None,
                 color_func: Optional[Callable] = None,
                 unit: str = '',
                 scale: float = 1.0,
                 ref_key: Optional[Union[str, Callable]] = None):
        """
        Configure how a field should be formatted
        
        Args:
            name: Display name for the header
            key: Data key or function to extract value from data object
            format_func: Function for formatting the value
            color_func: Function for applying color
            unit: Unit to append to the value (like %, $, etc.)
            scale: Scale factor to apply to numeric values (e.g., 0.000001 for millions)
            ref_key: Reference key for comparative formatting (e.g., for price coloring)
        """
        self.name = name
        self.key = key
        self.format_func = format_func
        self.color_func = color_func
        self.unit = unit
        self.scale = scale
        self.ref_key = ref_key

class BaseFormatter:
    """Base class for data formatters with configurable options"""
    
    def __init__(self, color_scheme: ColorScheme = None):
        """Initialize with optional custom color scheme"""
        self.color_scheme = color_scheme or ColorScheme()
        self.field_formatters = []
        
    def add_field(self, field_formatter: FieldFormatter) -> 'BaseFormatter':
        """Add a field formatter to the configuration"""
        self.field_formatters.append(field_formatter)
        return self  # Allow chaining
        
    def format_value(self, value: Any) -> str:
        """Format a value as string with proper formatting"""
        if isinstance(value, float):
            return f"{value:,.2f}"
        return str(value)
        
    def color_change(self, value: float, unit: str = '%') -> str:
        """Format and colorize a value that represents change"""
        formatted = self.format_value(value)
        if value > 0:
            return f"{self.color_scheme.positive_color}{self.color_scheme.emphasis}+{formatted}{unit}{self.color_scheme.reset}"
        elif value < 0:
            return f"{self.color_scheme.negative_color}{self.color_scheme.emphasis}{formatted}{unit}{self.color_scheme.reset}"
        return f"{formatted}{unit}"
        
    def color_price(self, price: float, ref_price: float) -> str:
        """Format and colorize a price based on a reference price"""
        formatted = self.format_value(price)
        if price > ref_price:
            return f"{self.color_scheme.positive_color}{self.color_scheme.emphasis}{formatted}{self.color_scheme.reset}"
        elif price < ref_price:
            return f"{self.color_scheme.negative_color}{self.color_scheme.emphasis}{formatted}{self.color_scheme.reset}"
        return formatted
    
    def get_field_value(self, data: Dict[str, Any], field: FieldFormatter) -> Any:
        """Extract a field value from data using the field's key"""
        if callable(field.key):
            return field.key(data)
        return data.get(field.key, None)
    
    def get_headers(self) -> List[str]:
        """Get the list of headers for display"""
        return [field.name for field in self.field_formatters]
    
    def format_row(self, data: Dict[str, Any], **kwargs) -> List[Any]:
        """Format a data row according to the field formatters"""
        result = []
        
        for field in self.field_formatters:
            value = self.get_field_value(data, field)
            
            if value is None:
                result.append("N/A")
                continue
                
            # Apply scaling if needed
            if isinstance(value, (int, float)) and field.scale != 1.0:
                value = value * field.scale
            
            # Apply custom formatter if provided
            if field.format_func:
                formatted = field.format_func(value, data, **kwargs)
            else:
                formatted = self.format_value(value)
                if field.unit:
                    formatted = f"{formatted}{field.unit}"
            
            # Apply coloring if provided
            if field.color_func and isinstance(value, (int, float)):
                ref_value = None
                if field.ref_key:
                    if callable(field.ref_key):
                        ref_value = field.ref_key(data)
                    else:
                        ref_value = data.get(field.ref_key)
                
                # Only apply color function if reference value exists and is a number
                if ref_value is not None and isinstance(ref_value, (int, float)):
                    try:
                        formatted = field.color_func(value, ref_value, formatted)
                    except (TypeError, ValueError) as e:
                        # Fallback to uncolored if coloring fails
                        pass
                        
            result.append(formatted)
            
        return result
    
    def format_as_yaml(self, data: List[Dict[str, Any]], **kwargs) -> str:
        """Format data as YAML string.
        
        Args:
            data: List of data objects to format
            **kwargs: Additional formatting options
            
        Returns:
            Formatted YAML string
        """
        # Process each data item to create a clean dictionary
        processed_data = []
        
        for item in data:
            entry = {}
            for field in self.field_formatters:
                value = self.get_field_value(item, field)
                
                # Clean ANSI color codes from values if present
                if isinstance(value, str):
                    value = self._clean_ansi_codes(value)
                
                # Handle special types (like datetime)
                if isinstance(value, (datetime, date)):
                    value = value.isoformat()
                
                entry[field.name] = value
            processed_data.append(entry)
            
        # Convert to YAML string
        try:
            return yaml.dump(processed_data, sort_keys=False, default_flow_style=False,
                            allow_unicode=True, width=120, indent=2)
        except Exception as e:
            return f"Error formatting as YAML: {str(e)}"
    
    def _clean_ansi_codes(self, text: str) -> str:
        """Remove ANSI color codes from text."""
        import re
        ansi_escape = re.compile(r'\x1B(?:[@-Z\\-_]|\[[0-?]*[ -/]*[@-~])')
        return ansi_escape.sub('', text)
    
    def get_terminal_width() -> int:
        """Get the current terminal width, with fallback to 80 if not available."""
        try:
            return shutil.get_terminal_size().columns
        except (AttributeError, ValueError, OSError):
            return 80  # Fallback width if terminal size can't be determined

    def truncate_text(text: str, max_width: int) -> str:
        """Truncate text if it exceeds max_width and add ellipsis."""
        if len(text) <= max_width:
            return text
        return text[:max_width-3] + '...'

    def calculate_column_widths(rows: List[List], headers: List[str], term_width: int) -> List[int]:
        """Calculate optimal column widths based on content and terminal width."""
        # Calculate the initial width for each column based on content
        col_widths = [max(len(str(row[i])) if i < len(row) else 0 
                      for row in rows + [headers]) for i in range(len(headers))]
        
        # Calculate the total width needed including separators
        # Each column needs: content width + 2 spaces + 1 separator (|)
        needed_width = sum(col_widths) + (3 * len(col_widths)) + 1
        
        # If table fits, return the calculated widths
        if needed_width <= term_width:
            return col_widths
        
        # Otherwise, adjust column widths proportionally
        excess_width = needed_width - term_width
        
        # Calculate percentage distribution for reduction
        total_width = sum(col_widths)
        adjusted_widths = []
        
        remaining_excess = excess_width
        remaining_cols = len(col_widths)
        
        # Ensure minimum width of 3 for each column (to fit at least "...")
        for i, width in enumerate(col_widths):
            # Calculate proportional reduction
            reduction = int((width / total_width) * excess_width)
            # Ensure we don't reduce below minimum width
            if width - reduction < 3:
                reduction = max(0, width - 3)
            
            adjusted_width = max(3, width - reduction)
            adjusted_widths.append(adjusted_width)
            
            remaining_excess -= (width - adjusted_width)
            remaining_cols -= 1
        
        return adjusted_widths

    def display_table(self, data: List[Dict[str, Any]], title: str = None, format_type: str = 'table', **kwargs) -> None:
        """Display formatted data according to the specified format type.
        
        Args:
            data: List of data objects to format
            title: Optional title for the display
            format_type: Output format ('table' or 'yaml')
            **kwargs: Additional formatting options
        """
        if format_type.lower() == 'yaml':
            # Format and display as YAML
            if title:
                print(f"\n{self.color_scheme.emphasis}{title}{self.color_scheme.reset}")
            
            if not data:
                print("\nNo data available.")
                return
                
            yaml_str = self.format_as_yaml(data, **kwargs)
            print(yaml_str)
            return
        
        # Default to table format
        rows = [self.format_row(item, **kwargs) for item in data]
        headers = self.get_headers()
        
        if title:
            print(f"\n{self.color_scheme.emphasis}{title}{self.color_scheme.reset}")
        
        if not rows:
            print("\nNo data available.")
            return
        
        term_width = get_terminal_width()
        
        try:
            # Try to use tabulate with auto-detected terminal width
            from tabulate import tabulate
            
            # Check if using tabulate's default width would exceed terminal
            table_str = tabulate(rows, headers=headers, tablefmt='grid')
            table_lines = table_str.split('\n')
            max_line_width = max(len(line) for line in table_lines)
            
            if max_line_width > term_width:
                # If table is too wide, we'll use our custom formatter instead
                raise ImportError("Table too wide for default tabulate formatting")
                
            print(table_str)
            
        except ImportError:
            # Custom implementation with width adjustment
            col_widths = calculate_column_widths(rows, headers, term_width)
            
            # Create header row
            header_row = ' | '.join(f"{truncate_text(str(headers[i]), col_widths[i]):{col_widths[i]}}" 
                                  for i in range(len(headers)))
            separator = '-+-'.join('-' * width for width in col_widths)
            border = '+' + separator.replace('-', '-', 1).replace('+', '+', len(headers) - 1) + '+'
            
            # Print header
            print(border)
            print('| ' + header_row + ' |')
            print(border)
            
            # Print data rows with separators
            for row in rows:
                data_row = ' | '.join(
                    f"{truncate_text(str(row[i]) if i < len(row) else '', col_widths[i]):{col_widths[i]}}" 
                    for i in range(len(headers))
                )
                print('| ' + data_row + ' |')
                print(border)  # Add separator after each row
        else:
            print("\nNo data available.")

class StockFormatter(BaseFormatter):
    """Specialized formatter for stock data"""
    
    def __init__(self, trend_days: int = 10, full_trend: bool = False, only_trend: bool = False):
        super().__init__()
        self.trend_days = trend_days
        self.full_trend = full_trend
        self.only_trend = only_trend
        self._configure_fields()
    
    def _get_stock_code(self, data: Dict[str, Any]) -> str:
        """Get stock code from data, checking multiple possible field names."""
        # Check various possible field names for stock code in order of preference
        for field_name in ['代码', 'stock_code', 'code']:
            code = data.get(field_name)
            if code:
                return code
        return ''  # Return empty string if no code found
    
    def _configure_fields(self):
        """Template method that configures fields in a specific order"""
        # Clear existing fields
        self.field_formatters = []
        
        # Add basic identification fields
        self._add_basic_fields()
        
        # Add categorized field groups if not in trend-only mode
        if not self.only_trend:
            # Add hook for custom fields at the beginning
            self._add_pre_standard_fields()
            
            # Add standard categorized fields
            self._add_price_fields()
            self._add_change_fields()
            self._add_trading_fields()
            self._add_valuation_fields()
            self._add_company_fields()
            self._add_historical_fields()
            
            # Add hook for custom fields at the end
            self._add_post_standard_fields()
        
        # Add trend field (always included)
        self._add_trend_fields()
        
        # Final hook for any additional customization
        self._finalize_fields()
    
    def _add_basic_fields(self):
        """Add basic identification fields (code and name)"""
        # Use a function to extract the code, checking multiple field names
        self.add_field(FieldFormatter("代码", 
                                     key=lambda data: self._get_stock_code(data)))
        self.add_field(FieldFormatter("名称", "名称"))
    
    def _add_pre_standard_fields(self):
        """Hook for subclasses to add fields before standard fields"""
        pass
    
    def _add_price_fields(self):
        """Add price-related fields"""
        # Current price with coloring relative to last close
        self.add_field(FieldFormatter(
            "当前价", 
            "最新价",
            color_func=lambda price, ref_price, formatted: self.color_price(float(price), float(ref_price)),
            ref_key="昨收"
        ))
        
        # Opening price with coloring
        self.add_field(FieldFormatter(
            "开盘价", 
            "今开",
            color_func=lambda price, ref_price, formatted: self.color_price(float(price), float(ref_price)),
            ref_key="昨收"
        ))
        
        # High price with coloring
        self.add_field(FieldFormatter(
            "最高价", 
            "最高",
            color_func=lambda price, ref_price, formatted: self.color_price(float(price), float(ref_price)),
            ref_key="昨收"
        ))
        
        # Low price with coloring
        self.add_field(FieldFormatter(
            "最低价", 
            "最低",
            color_func=lambda price, ref_price, formatted: self.color_price(float(price), float(ref_price)),
            ref_key="昨收"
        ))
        
        # Previous close
        self.add_field(FieldFormatter("昨收", "昨收"))
    
    def _add_change_fields(self):
        """Add change-related fields"""
        # Change percentage field
        self.add_field(FieldFormatter(
            "涨跌幅", 
            "涨跌幅",
            color_func=lambda value, _, formatted: self.color_change(value)
        ))
        
        # Change amount field
        self.add_field(FieldFormatter(
            "涨跌额", 
            "涨跌额",
            color_func=lambda value, _, formatted: self.color_price(value, 0)
        ))
        
        self.add_field(FieldFormatter("振幅", "振幅", unit="%"))
        
        # Rise speed
        self.add_field(FieldFormatter(
            "涨速", 
            "涨速",
            color_func=lambda value, _, formatted: self.color_change(value)
        ))
        
        # 5-minute change
        self.add_field(FieldFormatter(
            "5分涨幅", 
            "5分钟涨跌",
            color_func=lambda value, _, formatted: self.color_change(value)
        ))
        
        # 60-day change
        self.add_field(FieldFormatter(
            "60日涨幅", 
            "60日涨跌幅",
            color_func=lambda value, _, formatted: self.color_change(value)
        ))
        
        # Year-to-date change
        self.add_field(FieldFormatter(
            "年初至今", 
            "年初至今涨跌幅",
            color_func=lambda value, _, formatted: self.color_change(value)
        ))
    
    def _add_trading_fields(self):
        """Add trading-related fields"""
        # Volume in millions
        self.add_field(FieldFormatter("成交量(M)", "成交量", scale=0.000001))
        
        # Turnover in millions
        self.add_field(FieldFormatter("成交额(M)", "成交额", scale=0.000001))
        
        # Volume ratio
        self.add_field(FieldFormatter("量比", "量比"))
        
        # Turnover rate with unit
        self.add_field(FieldFormatter("换手率", "换手率", unit="%"))
    
    def _add_valuation_fields(self):
        """Add valuation-related fields"""
        # P/E ratio
        self.add_field(FieldFormatter("市盈率", "市盈率-动态"))
        
        # P/B ratio
        self.add_field(FieldFormatter("市净率", "市净率"))
        
        # Market cap in billions
        self.add_field(FieldFormatter("总市值(B)", "总市值", scale=0.00000001))
        
        # Floating market cap in billions
        self.add_field(FieldFormatter("流通值(B)", "流通市值", scale=0.00000001))
        
        # Dividend yield
        self.add_field(FieldFormatter(
            "股息率", 
            key=lambda data: self._get_stock_code(data),
            format_func=lambda code, data, **kwargs: self._get_dividend_yield(
                code, kwargs.get('indicators_cache', {})
            )
        ))
    
    def _get_dividend_yield(self, code: str, indicators_cache: Dict[str, Any]) -> str:
        """Get dividend yield from indicators cache"""
        dv_ratio = indicators_cache.get(code, {}).get('dv_ratio', None)
        if dv_ratio is not None:
            try:
                return f"{float(dv_ratio):.2f}%"
            except (ValueError, TypeError):
                pass
        return 'N/A'
    
    def _add_company_fields(self):
        """Add company information fields"""
        # Industry field with custom extraction from stock_info_cache
        self.add_field(FieldFormatter(
            "行业", 
            key=lambda data: self._get_stock_code(data),
            format_func=lambda code, data, **kwargs: kwargs.get('stock_info_cache', {}).get(code, {}).get('行业', 'N/A')
        ))
        
        # Total shares in billions (from stock_info_cache)
        self.add_field(FieldFormatter(
            "总股本(B)", 
            key=lambda data: self._get_stock_code(data),
            format_func=lambda code, data, **kwargs: self.format_value(
                float(kwargs.get('stock_info_cache', {}).get(code, {}).get('总股本', 0)) * 0.00000001
            )
        ))
        
        # Floating shares in billions (from stock_info_cache)
        self.add_field(FieldFormatter(
            "流通股(B)", 
            key=lambda data: self._get_stock_code(data),
            format_func=lambda code, data, **kwargs: self.format_value(
                float(kwargs.get('stock_info_cache', {}).get(code, {}).get('流通股', 0)) * 0.00000001
            )
        ))
        
        # Listing date (from stock_info_cache)
        self.add_field(FieldFormatter(
            "上市时间", 
            key=lambda data: self._get_stock_code(data),
            format_func=lambda code, data, **kwargs: self.format_listing_date(
                kwargs.get('stock_info_cache', {}).get(code, {}).get('上市时间', 'N/A')
            )
        ))
        
    def _add_historical_fields(self):
        """Add historical data fields"""
        # Historical high price
        self.add_field(FieldFormatter(
            "历史最高", 
            key=lambda data: self._get_stock_code(data),
            format_func=lambda code, data, **kwargs: self.format_historical_price(
                code, "high_price", data.get('昨收', 0), kwargs.get('historical_data', {})
            )
        ))
        
        # High date
        self.add_field(FieldFormatter(
            "最高日期", 
            key=lambda data: self._get_stock_code(data),
            format_func=lambda code, data, **kwargs: kwargs.get('historical_data', {}).get(code, {}).get('high_date', 'N/A')
        ))
        
        # Historical low price
        self.add_field(FieldFormatter(
            "历史最低", 
            key=lambda data: self._get_stock_code(data),
            format_func=lambda code, data, **kwargs: self.format_historical_price(
                code, "low_price", data.get('昨收', 0), kwargs.get('historical_data', {})
            )
        ))
        
        # Low date
        self.add_field(FieldFormatter(
            "最低日期", 
            key=lambda data: self._get_stock_code(data),
            format_func=lambda code, data, **kwargs: kwargs.get('historical_data', {}).get(code, {}).get('low_date', 'N/A')
        ))
    
    def _add_trend_fields(self):
        """Add trend visualization field"""
        self.add_field(FieldFormatter(
            f"{self.trend_days}日走势", 
            key=lambda data: self._get_stock_code(data),  # Use the new helper method
            format_func=lambda code, data, **kwargs: self.format_trend(
                code, kwargs.get('trends_cache', {}), self.trend_days, self.full_trend
            )
        ))
    
    def _add_post_standard_fields(self):
        """Hook for subclasses to add fields after standard fields"""
        pass
    
    def _finalize_fields(self):
        """Hook for final customization of fields"""
        pass
    
    def format_listing_date(self, listing_date_value: Any) -> str:
        """Format listing date from YYYYMMDD to YYYY-MM-DD"""
        if listing_date_value != 'N/A':
            try:
                return datetime.strptime(str(int(listing_date_value)), '%Y%m%d').strftime('%Y-%m-%d')
            except (ValueError, TypeError):
                pass
        return 'N/A'
    
    def format_historical_price(self, code: str, price_type: str, last_close: float, historical_data: Dict[str, Any]) -> str:
        """Format and color historical price data"""
        price = historical_data.get(code, {}).get(price_type, 0)
        if price:
            return self.color_price(float(price), float(last_close))
        return 'N/A'
    
    def format_trend(self, code: str, trends_cache: Dict[str, List[float]], trend_days: int, full_trend: bool = False) -> str:
        """Format trend data with arrows or triangles"""
        from lib.display_utils import format_trend_arrow, format_trend_triangle
        trend_data = trends_cache.get(code, [0] * trend_days)
        if len(trend_data) < trend_days:
            # Pad with zeros if not enough data
            trend_data = [0] * (trend_days - len(trend_data)) + trend_data
        display_data = trend_data[-trend_days:]
        if full_trend or trend_days <= 30:
            # Display daily trend
            result = ''.join(format_trend_arrow(chg) for chg in display_data)
        else:
            # Display weekly trend
            week_size = 5
            result = ''
            for i in range(0, len(display_data), week_size):
                week_data = display_data[i:i+week_size]
                up_count = sum(1 for x in week_data if x > 0)
                down_count = sum(1 for x in week_data if x < 0)
                result += format_trend_triangle(up_count, down_count)
        display_width = (trend_days if trend_days <= 30 or full_trend else trend_days // 5)
        return result.ljust(display_width)

# Example of creating a custom formatter by subclassing
class CompactStockFormatter(StockFormatter):
    """A more compact version of stock formatter with fewer fields"""
    def _add_company_fields(self):
        """Override to only include industry field"""
        self.add_field(FieldFormatter(
            "行业", 
            key=lambda data: data.get('代码'),
            format_func=lambda code, data, **kwargs: kwargs.get('stock_info_cache', {}).get(code, {}).get('行业', 'N/A')
        ))
    
    def _add_historical_fields(self):
        """Skip historical fields to make display more compact"""
        pass
    
    def _add_post_standard_fields(self):
        """Add market cap after standard fields"""
        self.add_field(FieldFormatter("总市值(B)", "总市值", scale=0.00000001))

class TickerStockFormatter(StockFormatter):
    """
    Specialized formatter for the ticker application, including dividend yield
    and custom row coloring.
    """

    def _format_dividend_yield_value(self, code: str, indicators_cache: Dict[str, Any]) -> str:
        """Formats the dividend yield value."""
        if not indicators_cache or code not in indicators_cache:
            return "N/A"
        
        indicator_data = indicators_cache.get(code, {})
        # Assumes '股息率' is the standardized key after fetching and processing
        dv_ratio = indicator_data.get('股息率', 'N/A')

        if isinstance(dv_ratio, (int, float)):
            return f"{float(dv_ratio):.2f}%"
        
        if isinstance(dv_ratio, str):
            # Remove '%' if present and attempt conversion
            if '%' in dv_ratio:
                dv_ratio = dv_ratio.replace('%', '')
            try:
                dv_ratio_float = float(dv_ratio)
                return f"{dv_ratio_float:.2f}%"
            except (ValueError, TypeError):
                return "N/A" # Failed conversion
                
        return "N/A" # Fallback for other types or unhandled cases

    def _add_post_standard_fields(self):
        """Add dividend yield after standard fields."""
        super()._add_post_standard_fields()
        # Dividend yield is added only if not in 'only_trend' mode.
        # The _configure_fields method in StockFormatter already ensures
        # _add_post_standard_fields is called only if not self.only_trend.
        self.add_field(FieldFormatter(
            "股息率(DV)",
            key=lambda data: self._get_stock_code(data),  # Use the helper method
            format_func=lambda code, data, **kwargs: self._format_dividend_yield_value(
                code, kwargs.get('indicators_cache', {})
            )
        ))

    def format_row(self, data: Dict[str, Any], **kwargs) -> List[Any]:
        """Formats a row and applies custom coloring."""
        # Get the formatted row from the parent class
        row = super().format_row(data, **kwargs)

        # Apply coloring to the entire row based on 涨跌幅 value
        change_pct = data.get('涨跌幅', 0)
        
        # Skip coloring if no change
        if change_pct == 0:
            return row
            
        # Determine color based on change value
        color = self.color_scheme.positive_color if change_pct > 0 else self.color_scheme.negative_color
            
        colored_row = []
        trend_chars = ['△', '▲', '▼', '▽', '⬆', '⬇', '↑', '↓']

        for item in row:
            item_str = str(item)
            
            # Check if the cell is part of the trend column by looking for trend characters
            # and existing trend-specific coloring.
            is_trend_cell = False
            if any(tc in item_str for tc in trend_chars):
                 # Further check if it has colors applied by the trend formatter itself
                if self.color_scheme.positive_color in item_str or \
                   self.color_scheme.negative_color in item_str or \
                   self.color_scheme.neutral_color in item_str: # Assuming neutral_color for some trend parts
                    is_trend_cell = True

            if is_trend_cell:
                # This is a trend column cell with its own coloring - preserve it
                colored_row.append(item_str)
                continue
            
            # For non-trend columns, strip any existing color codes before applying uniform row color
            clean_item = item_str
            if self.color_scheme.reset in clean_item:
                # Strip common color codes more comprehensively
                clean_item = clean_item.replace(self.color_scheme.positive_color, '')
                clean_item = clean_item.replace(self.color_scheme.negative_color, '')
                clean_item = clean_item.replace(self.color_scheme.neutral_color, '') # If neutral is used elsewhere
                clean_item = clean_item.replace(self.color_scheme.emphasis, '')
                clean_item = clean_item.replace(self.color_scheme.reset, '')
            
            # Apply uniform color for non-trend columns
            colored_row.append(f"{color}{clean_item}{self.color_scheme.reset}")
            
        return colored_row

# For backwards compatibility
def format_value(value: Any) -> str:
    """Format a value for display."""
    formatter = BaseFormatter()
    return formatter.format_value(value)

def color_change(value: float) -> str:
    """Format and colorize a percentage change value."""
    formatter = BaseFormatter()
    return formatter.color_change(value)
    
def color_price(price: float, ref_price: float) -> str:
    """Format and colorize a price value based on reference price."""
    formatter = BaseFormatter()
    return formatter.color_price(price, ref_price)

def format_changes(changes: List[float], trend_days: int, amplitude_data: List[float] = None, full_trend: bool = False) -> str:
    """Format a list of changes as trend arrows or triangles."""
    formatter = StockFormatter(trend_days=trend_days, full_trend=full_trend)
    return formatter.format_trend('dummy', {'dummy': changes}, trend_days, full_trend)

def format_common_row(stock_data: Dict[str, Any], trends_cache: Dict[str, List[float]], 
                     historical_data: Dict[str, Any], stock_info_cache: Dict[str, Any], 
                     trend_days: int, full_trend: bool = False, indicators_cache: Dict[str, Any] = None) -> List:
    """Format a standard data row for display."""
    formatter = create_stock_formatter(trend_days=trend_days, full_trend=full_trend)
    return formatter.format_row(stock_data, trends_cache=trends_cache, 
                               historical_data=historical_data, 
                               stock_info_cache=stock_info_cache,
                               indicators_cache=indicators_cache or {})

def format_trend_row(stock_data: Dict[str, Any], trends_cache: Dict[str, List[float]], trend_days: int, full_trend: bool = False) -> List:
    """Format a minimalistic trend row with only code, name and trend."""
    formatter = create_stock_formatter(trend_days=trend_days, full_trend=full_trend, only_trend=True)
    return formatter.format_row(stock_data, trends_cache=trends_cache)

def display_table(rows: List[List], headers: List[str], title: str = None, format_type: str = 'table') -> None:
    """Display a formatted table with the given rows and headers.
    
    Args:
        rows: List of data rows
        headers: List of column headers
        title: Optional title for the display
        format_type: Output format ('table' or 'yaml')
    """
    formatter = BaseFormatter()
    
    if format_type.lower() == 'yaml':
        # Convert rows and headers to dictionary format for YAML output
        data = []
        for row in rows:
            entry = {}
            for i, header in enumerate(headers):
                if i < len(row):
                    # Clean ANSI color codes if present
                    value = row[i]
                    if isinstance(value, str):
                        import re
                        ansi_escape = re.compile(r'\x1B(?:[@-Z\\-_]|\[[0-?]*[ -/]*[@-~])')
                        value = ansi_escape.sub('', value)
                    entry[header] = value
            data.append(entry)
            
        # Print title if provided
        if title:
            print(f"\n{formatter.color_scheme.emphasis}{title}{formatter.color_scheme.reset}")
            
        if data:
            try:
                yaml_str = yaml.dump(data, sort_keys=False, default_flow_style=False,
                                  allow_unicode=True, width=120, indent=2)
                print(yaml_str)
            except Exception as e:
                print(f"Error formatting as YAML: {str(e)}")
                # Fall back to table format
                format_type = 'table'
        else:
            print("\nNo data available.")
        
        # Return early if YAML format is used
        if format_type.lower() == 'yaml':
            return
            
    # Continue with table format if YAML failed or wasn't requested
    if title:
        print(f"\n{formatter.color_scheme.emphasis}{title}{formatter.color_scheme.reset}")
    
    if rows:
        try:
            # Try to use tabulate if available as it has better formatting options
            from tabulate import tabulate
            # Use 'grid' format which includes row separators
            print(tabulate(rows, headers=headers, tablefmt='grid'))
        except ImportError:
            # Fallback to a custom implementation if tabulate is not available
            # Calculate column widths
            col_widths = [max(len(str(row[i])) if i < len(row) else 0 
                          for row in rows + [headers]) for i in range(len(headers))]
            
            # Create header row
            header_row = ' | '.join(f"{headers[i]:{col_widths[i]}}" for i in range(len(headers)))
            separator = '-+-'.join('-' * width for width in col_widths)
            border = '+' + separator.replace('-', '-', 1).replace('+', '+', len(headers) - 1) + '+'
            
            # Print header
            print(border)
            print('| ' + header_row + ' |')
            print(border)
            
            # Print data rows with separators between each row
            for row in rows:
                data_row = ' | '.join(f"{str(row[i]):{col_widths[i]}}" if i < len(row) else ' ' * col_widths[i] 
                                  for i in range(len(headers)))
                print('| ' + data_row + ' |')
                print(border)  # This adds a separator after each row
    else:
        print("\nNo data available.")

def get_stock_headers(only_trend: bool = False, trend_days: int = 10, full_trend: bool = False) -> List[str]:
    """Get appropriate headers based on display mode."""
    formatter = create_stock_formatter(trend_days=trend_days, full_trend=full_trend, only_trend=only_trend)
    return formatter.get_headers()

def create_stock_formatter(trend_days: int = 10, full_trend: bool = False, only_trend: bool = False) -> StockFormatter:
    """Factory function to create a stock formatter with the given configuration"""
    return StockFormatter(trend_days=trend_days, full_trend=full_trend, only_trend=only_trend)
