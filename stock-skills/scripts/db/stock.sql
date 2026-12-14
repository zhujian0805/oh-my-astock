-- Create a schema named 'stock' to organize database objects related to stock market data
-- This schema will be created only if it doesn't already exist
CREATE SCHEMA IF NOT EXISTS stock;

-- Create a table to store historical data for Chinese A-share stocks
-- This table contains daily trading information including prices, volume, and trading indicators
-- Primary key is a combination of date and stock_code to uniquely identify each record
CREATE TABLE stock.stock_zh_a_hist (
    date TIMESTAMP NOT NULL,
    stock_code VARCHAR(20) NOT NULL,
    open_price NUMERIC(15, 4),
    close_price NUMERIC(15, 4),
    high_price NUMERIC(15, 4),
    low_price NUMERIC(15, 4),
    volume BIGINT,
    turnover NUMERIC(20, 4),
    amplitude NUMERIC(10, 4),
    price_change_rate NUMERIC(10, 4),
    price_change NUMERIC(15, 4),
    turnover_rate NUMERIC(10, 4),
    PRIMARY KEY (date, stock_code)
);

-- Create a dedicated database user for stock data operations
-- This user will have restricted permissions to the stock schema only
CREATE USER stock;
\password stock

-- Grant usage on schema
GRANT USAGE ON SCHEMA stock TO stock;

-- Grant privileges on existing tables
GRANT SELECT, INSERT, UPDATE, DELETE ON ALL TABLES IN SCHEMA stock TO stock;

-- Grant privileges on future tables (optional, recommended)
ALTER DEFAULT PRIVILEGES IN SCHEMA stock
GRANT SELECT, INSERT, UPDATE, DELETE ON TABLES TO stock;
