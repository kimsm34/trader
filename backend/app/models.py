from __future__ import annotations

from datetime import date, datetime
from decimal import Decimal
from typing import Optional

from sqlalchemy import BigInteger, Date, DateTime, ForeignKey, Index, Integer, JSON, Numeric, String, func
from sqlalchemy.orm import Mapped, mapped_column

from .db import Base


class Instrument(Base):
    __tablename__ = "instruments"

    ticker: Mapped[str] = mapped_column(String(32), primary_key=True)
    name: Mapped[Optional[str]] = mapped_column(String(255))
    asset_class: Mapped[str] = mapped_column(String(64), default="ETF")
    category: Mapped[Optional[str]] = mapped_column(String(64))
    currency: Mapped[str] = mapped_column(String(16), default="USD")
    exchange_code: Mapped[Optional[str]] = mapped_column(String(64))
    created_at: Mapped[datetime] = mapped_column(DateTime, server_default=func.now())
    updated_at: Mapped[datetime] = mapped_column(DateTime, server_default=func.now(), onupdate=func.now())


class InstrumentSource(Base):
    __tablename__ = "instrument_sources"

    source: Mapped[str] = mapped_column(String(64), primary_key=True)
    ticker: Mapped[str] = mapped_column(String(32), ForeignKey("instruments.ticker"), primary_key=True)
    source_name: Mapped[Optional[str]] = mapped_column(String(255))
    first_date: Mapped[Optional[date]] = mapped_column(Date)
    last_date: Mapped[Optional[date]] = mapped_column(Date)
    row_count: Mapped[int] = mapped_column(default=0)
    raw_metadata_json: Mapped[Optional[dict]] = mapped_column(JSON)
    updated_at: Mapped[datetime] = mapped_column(DateTime, server_default=func.now(), onupdate=func.now())


class Price(Base):
    __tablename__ = "prices"
    __table_args__ = (Index("idx_prices_source_date", "source", "price_date"),)

    source: Mapped[str] = mapped_column(String(64), primary_key=True)
    ticker: Mapped[str] = mapped_column(String(32), ForeignKey("instruments.ticker"), primary_key=True)
    price_date: Mapped[date] = mapped_column(Date, primary_key=True)
    open_price: Mapped[Optional[Decimal]] = mapped_column(Numeric(18, 6))
    high_price: Mapped[Optional[Decimal]] = mapped_column(Numeric(18, 6))
    low_price: Mapped[Optional[Decimal]] = mapped_column(Numeric(18, 6))
    close_price: Mapped[Optional[Decimal]] = mapped_column(Numeric(18, 6))
    adj_close: Mapped[Decimal] = mapped_column(Numeric(18, 6))
    volume: Mapped[Optional[int]] = mapped_column(BigInteger)
    updated_at: Mapped[datetime] = mapped_column(DateTime, server_default=func.now(), onupdate=func.now())


class Strategy(Base):
    __tablename__ = "strategies"

    id: Mapped[int] = mapped_column(Integer, primary_key=True, autoincrement=True)
    name: Mapped[str] = mapped_column(String(160))
    description: Mapped[Optional[str]] = mapped_column(String(500))
    created_at: Mapped[datetime] = mapped_column(DateTime, server_default=func.now())
    updated_at: Mapped[datetime] = mapped_column(DateTime, server_default=func.now(), onupdate=func.now())


class StrategyVersion(Base):
    __tablename__ = "strategy_versions"

    id: Mapped[int] = mapped_column(Integer, primary_key=True, autoincrement=True)
    strategy_id: Mapped[int] = mapped_column(Integer, ForeignKey("strategies.id"))
    version: Mapped[int] = mapped_column(Integer)
    spec_json: Mapped[dict] = mapped_column(JSON)
    spec_hash: Mapped[str] = mapped_column(String(64))
    created_at: Mapped[datetime] = mapped_column(DateTime, server_default=func.now())


class BacktestRun(Base):
    __tablename__ = "backtest_runs"

    id: Mapped[int] = mapped_column(Integer, primary_key=True, autoincrement=True)
    strategy_version_id: Mapped[int] = mapped_column(Integer, ForeignKey("strategy_versions.id"))
    name: Mapped[str] = mapped_column(String(180))
    source: Mapped[str] = mapped_column(String(64), default="yfinance")
    start_date: Mapped[date] = mapped_column(Date)
    end_date: Mapped[date] = mapped_column(Date)
    initial_capital: Mapped[Decimal] = mapped_column(Numeric(18, 2))
    settings_json: Mapped[Optional[dict]] = mapped_column(JSON)
    metrics_json: Mapped[Optional[dict]] = mapped_column(JSON)
    created_at: Mapped[datetime] = mapped_column(DateTime, server_default=func.now())


class BacktestEquityPoint(Base):
    __tablename__ = "backtest_equity_points"

    run_id: Mapped[int] = mapped_column(Integer, ForeignKey("backtest_runs.id"), primary_key=True)
    price_date: Mapped[date] = mapped_column(Date, primary_key=True)
    equity: Mapped[Decimal] = mapped_column(Numeric(18, 6))
    cash: Mapped[Decimal] = mapped_column(Numeric(18, 6))
    drawdown: Mapped[Decimal] = mapped_column(Numeric(18, 6))
    gross_exposure: Mapped[Decimal] = mapped_column(Numeric(18, 6))
    net_exposure: Mapped[Decimal] = mapped_column(Numeric(18, 6))


class BacktestTrade(Base):
    __tablename__ = "backtest_trades"

    id: Mapped[int] = mapped_column(Integer, primary_key=True, autoincrement=True)
    run_id: Mapped[int] = mapped_column(Integer, ForeignKey("backtest_runs.id"))
    trade_date: Mapped[date] = mapped_column(Date)
    ticker: Mapped[str] = mapped_column(String(32))
    side: Mapped[str] = mapped_column(String(8))
    quantity: Mapped[Decimal] = mapped_column(Numeric(24, 8))
    price: Mapped[Decimal] = mapped_column(Numeric(18, 6))
    notional: Mapped[Decimal] = mapped_column(Numeric(18, 6))
    reason: Mapped[Optional[str]] = mapped_column(String(255))
