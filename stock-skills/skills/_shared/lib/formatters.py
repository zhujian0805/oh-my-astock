import pandas as pd
from typing import List, Dict

class ResultFormatter:
    """Handles formatting and displaying analysis results"""
    @staticmethod
    def configure_display_settings():
        pd.set_option('display.float_format', lambda x: '{:.2f}'.format(x))
        pd.set_option('display.max_columns', None)
        pd.set_option('display.width', None)
        pd.set_option('display.colheader_justify', 'right')
        pd.set_option('display.precision', 2)
        pd.set_option('display.unicode.east_asian_width', True)

    @staticmethod
    def get_column_names() -> Dict[str, str]:
        return {
            'Date': '日期',
            'Code': '股票代码',
            'Open': '开盘',
            'High': '最高',
            'Low': '最低',
            'Close': '收盘',
            'Change%': '涨跌幅(%)',
            'Change': '涨跌额',
            'Amplitude': '振幅(%)',
            'Volume': '成交量',
            'Amount': '成交额(亿)',
            'Turnover': '换手率(%)'
        }

    @staticmethod
    def get_column_spaces() -> Dict[str, int]:
        return {
            '日期': 20,
            '股票代码': 10,
            '开盘': 12,
            '最高': 12,
            '最低': 12,
            '收盘': 12,
            '涨跌幅(%)': 12,
            '涨跌额': 12,
            '振幅(%)': 12,
            '成交量': 15,
            '成交额(亿)': 12,
            '换手率(%)': 12
        }

    def format_results(self, growth_streaks: Dict, min_growth: float):
        movement_type = "上涨" if min_growth > 0 else "下跌"
        threshold = abs(min_growth)
        
        for days, stocks in growth_streaks.items():
            if stocks:
                print(f"\n{'📈' if min_growth > 0 else '📉'} {days}天连续{movement_type}股票 (日{movement_type}>{threshold}%):")
                for dates_list, rows_list, rates in stocks:
                    self._display_stock_data(dates_list, rows_list, rates)

    def _display_stock_data(self, dates_list: List, rows_list: List, rates: List):
        summary_df = self._create_summary_df(dates_list, rows_list, rates)
        detail_df = self._create_detail_df(dates_list, rows_list)
        combined_df = pd.concat([summary_df, detail_df], ignore_index=True)
        self.configure_display_settings()
        self._print_formatted_table(combined_df)

    def _create_summary_df(self, dates_list: List, rows_list: List, rates: List) -> pd.DataFrame:
        total_change = self._calculate_total_change(rates)
        avg_volume = self._calculate_average_volume(rows_list)

        # Check if turnover column exists
        turnover_sum = 0.0
        if '换手率' in rows_list[0].index:
            turnover_sum = sum(row['换手率'] for row in rows_list)

        return pd.DataFrame([{
            'Date': f"◆ {len(dates_list)} days total",
            'Code': rows_list[0]['股票代码'],
            'Open': rows_list[0]['开盘'],
            'High': max(row['最高'] for row in rows_list),
            'Low': min(row['最低'] for row in rows_list),
            'Close': rows_list[-1]['收盘'],
            'Change%': total_change,
            'Change': sum(row['涨跌额'] for row in rows_list),
            'Amplitude': max(row['振幅'] for row in rows_list),
            'Volume': avg_volume,
            'Amount': sum(row['成交额'] for row in rows_list)/100000000,
            'Turnover': turnover_sum
        }])

    def _calculate_total_change(self, rates: List) -> float:
        """Calculate the total change from the rates."""
        return sum(rates)

    def _calculate_average_volume(self, rows_list: List) -> float:
        """Calculate the average volume from the rows."""
        return sum(row['成交量'] for row in rows_list) / len(rows_list)

    def _create_detail_df(self, dates_list: List, rows_list: List) -> pd.DataFrame:
        detail_rows = []
        for date, row in zip(dates_list, rows_list):
            # Check if turnover column exists
            turnover_value = 0.0
            if '换手率' in row.index:
                turnover_value = row['换手率']

            detail_rows.append({
                'Date': f"├─{date.strftime('%Y-%m-%d')}",
                'Code': '',
                'Open': row['开盘'],
                'High': row['最高'],
                'Low': row['最低'],
                'Close': row['收盘'],
                'Change%': row['涨跌幅'],
                'Change': row['涨跌额'],
                'Amplitude': row['振幅'],
                'Volume': row['成交量'],
                'Amount': row['成交额']/100000000,
                'Turnover': turnover_value
            })
        return pd.DataFrame(detail_rows)

    def _print_formatted_table(self, df: pd.DataFrame):
        """Print a table with fixed column widths to avoid mis-alignment across outputs.

        This pre-formats each cell to a fixed width using get_column_spaces(), then
        delegates to display_table. Numeric values are right-aligned, text left-aligned.
        """
        df = df.rename(columns=self.get_column_names())

        # Determine target widths per column (fallback to get_column_spaces())
        col_spaces = self.get_column_spaces()
        headers = df.columns.tolist()

        # Use wcwidth to measure display width (handles CJK and fullwidth characters)
        try:
            from wcwidth import wcswidth
        except Exception:
            def wcswidth(s):
                return len(s)

        import re
        ANSI_RE = re.compile(r'\x1b\[[0-9;]*m')

        def display_width(s: str) -> int:
            return wcswidth(ANSI_RE.sub('', '' if s is None else str(s)))

        def pad_to_width(s: str, width: int, align: str = 'left') -> str:
            s = '' if s is None else str(s)
            # truncate by display width
            if display_width(s) > width:
                # truncate preserving display width
                truncated = ''
                for ch in s:
                    if display_width(truncated + ch) > width - 3:
                        truncated = truncated + '...'
                        break
                    truncated += ch
                s = truncated
            pad = width - display_width(s)
            if align == 'right':
                return ' ' * pad + s
            elif align == 'center':
                left = pad // 2
                right = pad - left
                return ' ' * left + s + ' ' * right
            else:
                return s + ' ' * pad

        # Build raw string representations (no padding) to measure needed widths
        raw_rows = []
        for _, row in df.iterrows():
            raw_row = []
            for h in headers:
                val = row.get(h, '') if hasattr(row, 'get') else row[h]
                if pd.isna(val):
                    s = ''
                elif isinstance(val, float):
                    s = f"{val:,.2f}"
                elif isinstance(val, int):
                    s = f"{val:d}"
                else:
                    s = str(val)
                raw_row.append(s)
            raw_rows.append(raw_row)

        # Compute final widths using max of header, data, and configured col_spaces
        widths = []
        for i, h in enumerate(headers):
            max_data_w = max((display_width(r[i]) for r in raw_rows), default=0)
            header_w = display_width(h)
            configured = col_spaces.get(h, 12)
            # Add one extra padding column to account for CJK/terminal width differences
            widths.append(max(configured, header_w, max_data_w) + 1)

        # Now format headers and rows to those widths
        # Left-align headers to avoid CJK ambiguous-width centering issues
        formatted_headers = [pad_to_width(h, w, align='left') for h, w in zip(headers, widths)]

        formatted_rows = []
        number_re = re.compile(r'^-?[0-9,]+(\.[0-9]+)?$')
        for raw_row in raw_rows:
            formatted_row = []
            for s, w in zip(raw_row, widths):
                # decide alignment: numbers right, else left
                align = 'right' if number_re.match(s.replace(' ', '')) else 'left'
                formatted_row.append(pad_to_width(s, w, align=align))
            formatted_rows.append(formatted_row)

        # Format headers to same widths (centered) using display width
        # Left-align headers to avoid CJK ambiguous-width centering issues
        formatted_headers = [pad_to_width(h, w, align='left') for h, w in zip(headers, widths)]

        # Render the table inline (avoid output_formatter) using preformatted headers/rows
        # Build horizontal border (account for one-space padding on both sides)
        sep = '+' + '+'.join(['-' * (w + 2) for w in widths]) + '+'
        # Render title
        print('\n' + '连续涨跌分析详情 / Consecutive Growth Analysis Details')
        print(sep)
        # Print ASCII/English header row only (remove Chinese header row for guaranteed alignment)
        ascii_headers = [
            'Date', 'Code', 'Open', 'High', 'Low', 'Close', 'Change%', 'Change', 'Amplitude', 'Volume', 'Amount', 'Turnover'
        ]
        formatted_ascii = [' ' + pad_to_width(a, w, align='center') + ' ' for a, w in zip(ascii_headers, widths)]
        print('|' + '|'.join(formatted_ascii) + '|')
        print(sep)
        # Print each row with same padding
        for r in formatted_rows:
            print('|' + '|'.join(' ' + cell + ' ' for cell in r) + '|')
            print(sep)
