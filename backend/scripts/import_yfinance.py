from __future__ import annotations

import argparse
import sys
from datetime import datetime, timezone
from decimal import Decimal
from pathlib import Path
from typing import Optional

import pandas as pd
from sqlalchemy.dialects.mysql import insert

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))

from app.db import Base, engine, session_scope  # noqa: E402
from app.models import Instrument, InstrumentSource, Price  # noqa: E402


DEFAULT_INSTRUMENTS = {
    "SPY": {"name": "SPDR S&P 500 ETF Trust", "category": "Broad Market", "exchange_code": "NYSE Arca"},
    "VTI": {"name": "Vanguard Total Stock Market ETF", "category": "Total Market", "exchange_code": "NYSE Arca"},
    "ITOT": {"name": "iShares Core S&P Total U.S. Stock Market ETF", "category": "Total Market", "exchange_code": "NYSE Arca"},
    "VOO": {"name": "Vanguard S&P 500 ETF", "category": "S&P 500", "exchange_code": "NYSE Arca"},
    "IVV": {"name": "iShares Core S&P 500 ETF", "category": "S&P 500", "exchange_code": "NYSE Arca"},
    "SPLG": {"name": "SPDR Portfolio S&P 500 ETF", "category": "S&P 500", "exchange_code": "NYSE Arca"},
    "RSP": {"name": "Invesco S&P 500 Equal Weight ETF", "category": "S&P 500", "exchange_code": "NYSE Arca"},
    "SSO": {"name": "ProShares Ultra S&P500", "category": "2x Leveraged", "exchange_code": "NYSE Arca"},
    "UPRO": {"name": "ProShares UltraPro S&P500", "category": "3x Leveraged", "exchange_code": "NYSE Arca"},
    "SPXL": {"name": "Direxion Daily S&P 500 Bull 3X Shares", "category": "3x Leveraged", "exchange_code": "NYSE Arca"},
    "IWM": {"name": "iShares Russell 2000 ETF", "category": "Small Cap", "exchange_code": "NYSE Arca"},
    "VTWO": {"name": "Vanguard Russell 2000 ETF", "category": "Small Cap", "exchange_code": "NASDAQ"},
    "UWM": {"name": "ProShares Ultra Russell2000", "category": "2x Leveraged", "exchange_code": "NYSE Arca"},
    "TNA": {"name": "Direxion Daily Small Cap Bull 3X Shares", "category": "3x Leveraged", "exchange_code": "NYSE Arca"},
    "QQQ": {"name": "Invesco QQQ Trust", "category": "Nasdaq 100", "exchange_code": "NASDAQ"},
    "QQQM": {"name": "Invesco NASDAQ 100 ETF", "category": "Nasdaq 100", "exchange_code": "NASDAQ"},
    "XLK": {"name": "Technology Select Sector SPDR Fund", "category": "Technology", "exchange_code": "NYSE Arca"},
    "VGT": {"name": "Vanguard Information Technology ETF", "category": "Technology", "exchange_code": "NYSE Arca"},
    "SMH": {"name": "VanEck Semiconductor ETF", "category": "Semiconductor", "exchange_code": "NASDAQ"},
    "SOXX": {"name": "iShares Semiconductor ETF", "category": "Semiconductor", "exchange_code": "NASDAQ"},
    "USD": {"name": "ProShares Ultra Semiconductors", "category": "2x Leveraged", "exchange_code": "NYSE Arca"},
    "SOXL": {"name": "Direxion Daily Semiconductor Bull 3X Shares", "category": "3x Leveraged", "exchange_code": "NYSE Arca"},
    "QLD": {"name": "ProShares Ultra QQQ", "category": "2x Leveraged", "exchange_code": "NYSE Arca"},
    "TQQQ": {"name": "ProShares UltraPro QQQ", "category": "3x Leveraged", "exchange_code": "NASDAQ"},
    "BIL": {"name": "SPDR Bloomberg 1-3 Month T-Bill ETF", "category": "Cash Equivalent", "exchange_code": "NYSE Arca"},
    "SGOV": {"name": "iShares 0-3 Month Treasury Bond ETF", "category": "Cash Equivalent", "exchange_code": "NYSE Arca"},
    "SCHD": {"name": "Schwab US Dividend Equity ETF", "category": "Dividend", "exchange_code": "NYSE Arca"},
}


def decimal_or_none(value) -> Optional[Decimal]:
    if pd.isna(value):
        return None
    return Decimal(str(round(float(value), 6)))


def int_or_none(value) -> Optional[int]:
    if pd.isna(value):
        return None
    return int(value)


def download(tickers: list[str], start: str) -> pd.DataFrame:
    import yfinance as yf

    raw = yf.download(
        tickers=tickers,
        start=start,
        auto_adjust=False,
        group_by="column",
        progress=False,
        threads=True,
    )
    if raw.empty:
        raise RuntimeError("No data returned from yfinance.")
    return raw


def field_frame(raw: pd.DataFrame, field: str, tickers: list[str]) -> pd.DataFrame:
    if isinstance(raw.columns, pd.MultiIndex):
        return raw[field][tickers]
    frame = raw[[field]].copy()
    frame.columns = tickers
    return frame


def import_prices(tickers: list[str], start: str, source: str) -> None:
    Base.metadata.create_all(bind=engine)
    raw = download(tickers, start)
    now = datetime.now(timezone.utc).replace(tzinfo=None)

    fields = {
        "open_price": field_frame(raw, "Open", tickers),
        "high_price": field_frame(raw, "High", tickers),
        "low_price": field_frame(raw, "Low", tickers),
        "close_price": field_frame(raw, "Close", tickers),
        "adj_close": field_frame(raw, "Adj Close", tickers),
        "volume": field_frame(raw, "Volume", tickers),
    }

    with session_scope() as session:
        for ticker in tickers:
            meta = DEFAULT_INSTRUMENTS.get(ticker, {})
            instrument_stmt = insert(Instrument).values(
                ticker=ticker,
                name=meta.get("name", ticker),
                asset_class="ETF",
                category=meta.get("category"),
                currency="USD",
                exchange_code=meta.get("exchange_code"),
            )
            instrument_stmt = instrument_stmt.on_duplicate_key_update(
                name=instrument_stmt.inserted.name,
                category=instrument_stmt.inserted.category,
                exchange_code=instrument_stmt.inserted.exchange_code,
            )
            session.execute(instrument_stmt)

            rows = []
            ticker_adj = fields["adj_close"][ticker].dropna()
            for price_date in ticker_adj.index:
                rows.append(
                    {
                        "source": source,
                        "ticker": ticker,
                        "price_date": price_date.date(),
                        "open_price": decimal_or_none(fields["open_price"].at[price_date, ticker]),
                        "high_price": decimal_or_none(fields["high_price"].at[price_date, ticker]),
                        "low_price": decimal_or_none(fields["low_price"].at[price_date, ticker]),
                        "close_price": decimal_or_none(fields["close_price"].at[price_date, ticker]),
                        "adj_close": decimal_or_none(fields["adj_close"].at[price_date, ticker]),
                        "volume": int_or_none(fields["volume"].at[price_date, ticker]),
                        "updated_at": now,
                    }
                )

            if rows:
                price_stmt = insert(Price).values(rows)
                price_stmt = price_stmt.on_duplicate_key_update(
                    open_price=price_stmt.inserted.open_price,
                    high_price=price_stmt.inserted.high_price,
                    low_price=price_stmt.inserted.low_price,
                    close_price=price_stmt.inserted.close_price,
                    adj_close=price_stmt.inserted.adj_close,
                    volume=price_stmt.inserted.volume,
                    updated_at=price_stmt.inserted.updated_at,
                )
                session.execute(price_stmt)

                source_stmt = insert(InstrumentSource).values(
                    source=source,
                    ticker=ticker,
                    source_name=meta.get("name", ticker),
                    first_date=rows[0]["price_date"],
                    last_date=rows[-1]["price_date"],
                    row_count=len(rows),
                    raw_metadata_json={"provider": "Yahoo Finance via yfinance"},
                    updated_at=now,
                )
                source_stmt = source_stmt.on_duplicate_key_update(
                    source_name=source_stmt.inserted.source_name,
                    first_date=source_stmt.inserted.first_date,
                    last_date=source_stmt.inserted.last_date,
                    row_count=source_stmt.inserted.row_count,
                    raw_metadata_json=source_stmt.inserted.raw_metadata_json,
                    updated_at=source_stmt.inserted.updated_at,
                )
                session.execute(source_stmt)
                print(f"Imported {ticker}: {len(rows)} rows")


def main() -> None:
    parser = argparse.ArgumentParser(description="Import ETF daily prices from yfinance into MySQL.")
    parser.add_argument(
        "--tickers",
        default="SPY,VTI,ITOT,VOO,IVV,SPLG,RSP,SSO,UPRO,SPXL,IWM,VTWO,UWM,TNA,QQQ,QQQM,XLK,VGT,SMH,SOXX,USD,SOXL,QLD,TQQQ,BIL,SGOV,SCHD",
        help="Comma-separated tickers",
    )
    parser.add_argument("--start", default="1999-01-01")
    parser.add_argument("--source", default="yfinance")
    args = parser.parse_args()

    tickers = [ticker.strip().upper() for ticker in args.tickers.split(",") if ticker.strip()]
    import_prices(tickers=tickers, start=args.start, source=args.source)


if __name__ == "__main__":
    main()
