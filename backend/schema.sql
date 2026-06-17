CREATE DATABASE IF NOT EXISTS etf_lab
  CHARACTER SET utf8mb4
  COLLATE utf8mb4_unicode_ci;

USE etf_lab;

CREATE TABLE IF NOT EXISTS instruments (
  ticker VARCHAR(32) PRIMARY KEY,
  name VARCHAR(255),
  asset_class VARCHAR(64) NOT NULL DEFAULT 'ETF',
  category VARCHAR(64),
  currency VARCHAR(16) NOT NULL DEFAULT 'USD',
  exchange_code VARCHAR(64),
  created_at DATETIME NOT NULL DEFAULT CURRENT_TIMESTAMP,
  updated_at DATETIME NOT NULL DEFAULT CURRENT_TIMESTAMP ON UPDATE CURRENT_TIMESTAMP
);

CREATE TABLE IF NOT EXISTS instrument_sources (
  source VARCHAR(64) NOT NULL,
  ticker VARCHAR(32) NOT NULL,
  source_name VARCHAR(255),
  first_date DATE,
  last_date DATE,
  row_count INT NOT NULL DEFAULT 0,
  raw_metadata_json JSON,
  updated_at DATETIME NOT NULL DEFAULT CURRENT_TIMESTAMP ON UPDATE CURRENT_TIMESTAMP,
  PRIMARY KEY (source, ticker),
  CONSTRAINT fk_instrument_sources_ticker
    FOREIGN KEY (ticker) REFERENCES instruments(ticker)
);

CREATE TABLE IF NOT EXISTS prices (
  source VARCHAR(64) NOT NULL,
  ticker VARCHAR(32) NOT NULL,
  price_date DATE NOT NULL,
  open_price DECIMAL(18, 6),
  high_price DECIMAL(18, 6),
  low_price DECIMAL(18, 6),
  close_price DECIMAL(18, 6),
  adj_close DECIMAL(18, 6) NOT NULL,
  volume BIGINT,
  updated_at DATETIME NOT NULL DEFAULT CURRENT_TIMESTAMP ON UPDATE CURRENT_TIMESTAMP,
  PRIMARY KEY (source, ticker, price_date),
  INDEX idx_prices_source_date (source, price_date),
  CONSTRAINT fk_prices_ticker
    FOREIGN KEY (ticker) REFERENCES instruments(ticker)
);
