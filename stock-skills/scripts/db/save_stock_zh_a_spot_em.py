import akshare as ak
import psycopg2
from psycopg2 import errors
from datetime import datetime
from datetime import timedelta
import os

DB_PARAMS = {
    "host": os.getenv("PG_HOST", "localhost"),
    "user": os.getenv("PG_USER", "stock"),
    "password": os.getenv("PG_PASSWORD"),
    "database": os.getenv("PG_DATABASE", "stock")
}

def fetch_and_save_stock_data():
    try:
        # Fetch stock data
        df = ak.stock_zh_a_spot_em()
        
        # Create database connection
        conn = psycopg2.connect(**DB_PARAMS)
        cur = conn.cursor()
        
        # Current timestamp in CST (UTC+8)
        current_time = (datetime.now() + timedelta(hours=8)).strftime('%Y-%m-%d %H:%M')
        
        # Insert data
        duplicates = 0
        for _, row in df.iterrows():
            try:
                cur.execute("""
                    INSERT INTO stock.stock_zh_a_spot_em (
                        date, stock_code, name, latest_price, price_change_rate, price_change,
                        volume, turnover, amplitude, high, low, open_today, close_yesterday,
                        volume_ratio, turnover_rate, dynamic_pe_ratio, pb_ratio,
                        total_market_value, circulating_market_value, price_increase_rate,
                        five_minute_price_change, sixty_day_price_change_rate,
                        year_to_date_price_change_rate
                    ) VALUES (
                        %s, %s, %s, %s, %s, %s, %s, %s, %s, %s, %s, %s, %s, %s, %s,
                        %s, %s, %s, %s, %s, %s, %s, %s
                    ) ON CONFLICT (date, stock_code) DO NOTHING
                """, (
                    current_time, row['代码'], row['名称'], row['最新价'], row['涨跌幅'],
                    row['涨跌额'], row['成交量'], row['成交额'], row['振幅'], row['最高'],
                    row['最低'], row['今开'], row['昨收'], row['量比'], row['换手率'],
                    row['市盈率-动态'], row['市净率'], row['总市值'], row['流通市值'],
                    row['涨速'], row['5分钟涨跌'], row['60日涨跌幅'], row['年初至今涨跌幅']
                ))
                if cur.rowcount == 0:
                    duplicates += 1
            except errors.UniqueViolation:
                conn.rollback()
                duplicates += 1
                continue
        
        # Commit the transaction
        conn.commit()
        print(f"Data saved successfully at {current_time}")
        if duplicates > 0:
            print(f"Found {duplicates} duplicate entries that were skipped")
        
    except Exception as e:
        print(f"Error: {e}")
        if conn:
            conn.rollback()
    finally:
        if cur:
            cur.close()
        if conn:
            conn.close()

if __name__ == "__main__":
    fetch_and_save_stock_data()
