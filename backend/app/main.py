from __future__ import annotations

import hashlib
import json
from datetime import date
from decimal import Decimal
from typing import Optional

import pandas as pd
from fastapi import FastAPI, HTTPException, Query
from fastapi.middleware.cors import CORSMiddleware
from pydantic import BaseModel, Field
from sqlalchemy import delete, desc, select

from .analytics import compare_payload
from .db import Base, engine, session_scope
from .models import BacktestEquityPoint, BacktestRun, BacktestTrade, Instrument, InstrumentSource, Price, Strategy, StrategyVersion
from .strategy_engine import normalize_spec, required_tickers, run_core_leveraged_dip_buyer


app = FastAPI(title="ETF Backtest Lab API", version="0.1.0")
DEFAULT_BACKTEST_PERIODS = [
    ("1Y", 1),
    ("3Y", 3),
    ("5Y", 5),
    ("10Y", 10),
    ("Max", None),
]
BACKTEST_ENGINE_SETTINGS = {"engine": "daily_adjusted_close_v1", "fees": 0, "slippage": 0}

app.add_middleware(
    CORSMiddleware,
    allow_origins=["http://localhost:5173", "http://127.0.0.1:5173"],
    allow_credentials=True,
    allow_methods=["*"],
    allow_headers=["*"],
)


class BacktestRequest(BaseModel):
    name: str = "QQQ 70/30 + QLD dip buyer"
    description: Optional[str] = None
    source: str = "yfinance"
    start: Optional[date] = None
    end: Optional[date] = None
    period_label: Optional[str] = None
    build_default_periods: bool = False
    initial_capital: float = Field(default=10000.0, gt=0)
    spec: dict = Field(default_factory=dict)


@app.on_event("startup")
def on_startup() -> None:
    Base.metadata.create_all(bind=engine)


@app.get("/api/health")
def health() -> dict:
    return {"status": "ok"}


@app.get("/api/instruments")
def instruments(source: Optional[str] = None) -> list[dict]:
    with session_scope() as session:
        stmt = select(Instrument)
        rows = session.execute(stmt).scalars().all()
        source_rows = {}
        if source:
            source_stmt = select(InstrumentSource).where(InstrumentSource.source == source)
            source_rows = {row.ticker: row for row in session.execute(source_stmt).scalars().all()}

        payload = []
        for row in rows:
            item = {
                "ticker": row.ticker,
                "name": row.name,
                "asset_class": row.asset_class,
                "category": row.category,
                "currency": row.currency,
                "exchange_code": row.exchange_code,
            }
            if source and row.ticker in source_rows:
                meta = source_rows[row.ticker]
                item.update(
                    {
                        "source": meta.source,
                        "first_date": meta.first_date.isoformat() if meta.first_date else None,
                        "last_date": meta.last_date.isoformat() if meta.last_date else None,
                        "row_count": meta.row_count,
                    }
                )
            payload.append(item)
        return sorted(payload, key=lambda x: x["ticker"])


@app.get("/api/sources")
def sources() -> list[dict]:
    with session_scope() as session:
        rows = session.execute(select(InstrumentSource)).scalars().all()
        return [
            {
                "source": row.source,
                "ticker": row.ticker,
                "first_date": row.first_date.isoformat() if row.first_date else None,
                "last_date": row.last_date.isoformat() if row.last_date else None,
                "row_count": row.row_count,
            }
            for row in rows
        ]


@app.get("/api/compare")
def compare(
    tickers: str = Query(..., description="Comma-separated tickers, e.g. QQQ,SMH,SPY"),
    source: str = "yfinance",
    start: Optional[date] = None,
    end: Optional[date] = None,
    normalize: float = 100.0,
    common_period: bool = True,
) -> dict:
    ticker_list = [ticker.strip().upper() for ticker in tickers.split(",") if ticker.strip()]
    if not ticker_list:
        raise HTTPException(status_code=400, detail="At least one ticker is required.")
    if len(ticker_list) > 12:
        raise HTTPException(status_code=400, detail="Compare up to 12 tickers at once.")

    with session_scope() as session:
        stmt = (
            select(Price.ticker, Price.price_date, Price.adj_close)
            .where(Price.source == source, Price.ticker.in_(ticker_list))
            .order_by(Price.price_date, Price.ticker)
        )
        rows = session.execute(stmt).all()

    if not rows:
        return compare_payload(pd.DataFrame(), ticker_list, start, end, normalize, common_period)

    frame = pd.DataFrame(rows, columns=["ticker", "date", "adj_close"])
    frame["date"] = pd.to_datetime(frame["date"])
    frame["adj_close"] = frame["adj_close"].astype(float)
    prices = frame.pivot(index="date", columns="ticker", values="adj_close")

    missing = [ticker for ticker in ticker_list if ticker not in prices.columns]
    if missing:
        raise HTTPException(status_code=404, detail=f"Missing price data for: {', '.join(missing)}")

    return compare_payload(prices, ticker_list, start, end, normalize, common_period)


def prices_for_tickers(ticker_list: list[str], source: str, start: Optional[date], end: Optional[date]) -> pd.DataFrame:
    with session_scope() as session:
        stmt = (
            select(Price.ticker, Price.price_date, Price.adj_close)
            .where(Price.source == source, Price.ticker.in_(ticker_list))
            .order_by(Price.price_date, Price.ticker)
        )
        if start is not None:
            stmt = stmt.where(Price.price_date >= start)
        if end is not None:
            stmt = stmt.where(Price.price_date <= end)
        rows = session.execute(stmt).all()

    if not rows:
        return pd.DataFrame()

    frame = pd.DataFrame(rows, columns=["ticker", "date", "adj_close"])
    frame["date"] = pd.to_datetime(frame["date"])
    frame["adj_close"] = frame["adj_close"].astype(float)
    return frame.pivot(index="date", columns="ticker", values="adj_close")


def common_prices_for_tickers(ticker_list: list[str], source: str, end: Optional[date]) -> pd.DataFrame:
    prices = prices_for_tickers(ticker_list, source, None, end)
    if prices.empty:
        return prices
    return prices[ticker_list].sort_index().dropna()


def slice_common_prices(common_prices: pd.DataFrame, period_label: Optional[str], start: Optional[date], end: Optional[date]) -> pd.DataFrame:
    if common_prices.empty:
        return common_prices

    resolved_end = pd.Timestamp(end) if end else common_prices.index.max()
    resolved_end = min(resolved_end, common_prices.index.max())

    if start:
        resolved_start = pd.Timestamp(start)
    else:
        period_years = dict(DEFAULT_BACKTEST_PERIODS).get(period_label or "Max")
        period_anchor = resolved_end if end else pd.Timestamp(date.today())
        resolved_start = common_prices.index.min() if period_years is None else period_anchor - pd.DateOffset(years=period_years)

    return common_prices.loc[(common_prices.index >= resolved_start) & (common_prices.index <= resolved_end)]


def run_payload(run: BacktestRun, points: list[BacktestEquityPoint], trades: list[BacktestTrade], spec: dict) -> dict:
    point_payload = [
        {
            "date": point.price_date.isoformat(),
            "equity": float(point.equity),
            "cash": float(point.cash),
            "drawdown": float(point.drawdown),
            "gross_exposure": float(point.gross_exposure),
            "net_exposure": float(point.net_exposure),
        }
        for point in points
    ]
    start_equity = point_payload[0]["equity"] if point_payload else 1.0
    return {
        "id": run.id,
        "name": run.name,
        "source": run.source,
        "start": run.start_date.isoformat(),
        "end": run.end_date.isoformat(),
        "period_label": (run.settings_json or {}).get("period_label"),
        "strategy_version_id": run.strategy_version_id,
        "initial_capital": float(run.initial_capital),
        "spec": spec,
        "metrics": run.metrics_json or {},
        "series": [
            {"date": point["date"], "strategy": round(point["equity"] / start_equity * 100.0, 4)}
            for point in point_payload
        ],
        "equity_points": point_payload,
        "trades": [
            {
                "id": trade.id,
                "date": trade.trade_date.isoformat(),
                "ticker": trade.ticker,
                "side": trade.side,
                "quantity": float(trade.quantity),
                "price": float(trade.price),
                "notional": float(trade.notional),
                "reason": trade.reason,
            }
            for trade in trades
        ],
    }


def preview_payload(name: str, source: str, period_label: Optional[str], initial_capital: float, spec: dict, result: dict) -> dict:
    start_equity = result["equity_points"][0]["equity"] if result["equity_points"] else 1.0
    return {
        "id": "preview",
        "name": name,
        "source": source,
        "start": result["start"],
        "end": result["end"],
        "period_label": period_label or "Custom",
        "strategy_version_id": None,
        "initial_capital": initial_capital,
        "spec": spec,
        "metrics": result["metrics"],
        "series": [
            {"date": point["date"], "strategy": round(point["equity"] / start_equity * 100.0, 4)}
            for point in result["equity_points"]
        ],
        "equity_points": result["equity_points"],
        "trades": [
            {
                "id": f"preview-{index + 1}",
                "date": trade["date"],
                "ticker": trade["ticker"],
                "side": trade["side"],
                "quantity": trade["quantity"],
                "price": trade["price"],
                "notional": trade["notional"],
                "reason": trade["reason"],
            }
            for index, trade in enumerate(result["trades"])
        ],
        "is_preview": True,
    }


def run_summary(run: BacktestRun) -> dict:
    return {
        "id": run.id,
        "name": run.name,
        "source": run.source,
        "start": run.start_date.isoformat(),
        "end": run.end_date.isoformat(),
        "period_label": (run.settings_json or {}).get("period_label"),
        "strategy_version_id": run.strategy_version_id,
        "initial_capital": float(run.initial_capital),
        "metrics": run.metrics_json or {},
        "created_at": run.created_at.isoformat() if run.created_at else None,
    }


def strategy_summary(version: StrategyVersion, strategy: Strategy, runs: list[BacktestRun]) -> dict:
    latest_run = runs[0] if runs else None
    return {
        "id": version.id,
        "strategy_id": strategy.id,
        "name": strategy.name,
        "description": strategy.description,
        "spec": version.spec_json,
        "spec_hash": version.spec_hash,
        "created_at": version.created_at.isoformat() if version.created_at else None,
        "latest_run": run_summary(latest_run) if latest_run else None,
        "runs": [run_summary(run) for run in runs],
    }


def get_or_create_strategy_version(session, name: str, description: Optional[str], spec: dict) -> tuple[Strategy, StrategyVersion]:
    spec_hash = hashlib.sha256(json.dumps(spec, sort_keys=True).encode("utf-8")).hexdigest()
    version = session.execute(select(StrategyVersion).where(StrategyVersion.spec_hash == spec_hash).order_by(StrategyVersion.id)).scalars().first()
    if version is not None:
        strategy = session.get(Strategy, version.strategy_id)
        if strategy is None:
            raise HTTPException(status_code=500, detail="Strategy version is missing its strategy.")
        return strategy, version

    strategy = Strategy(name=name, description=description)
    session.add(strategy)
    session.flush()

    version = StrategyVersion(strategy_id=strategy.id, version=1, spec_json=spec, spec_hash=spec_hash)
    session.add(version)
    session.flush()
    return strategy, version


def ensure_backtest_run(
    session,
    strategy: Strategy,
    version: StrategyVersion,
    prices: pd.DataFrame,
    source: str,
    initial_capital: float,
    period_label: Optional[str],
) -> BacktestRun:
    prices = prices.sort_index().dropna()
    if prices.empty:
        raise HTTPException(status_code=400, detail="No shared trading dates are available for this strategy period.")

    actual_start = prices.index[0].date()
    actual_end = prices.index[-1].date()
    capital = Decimal(str(round(initial_capital, 2)))
    existing = (
        session.execute(
            select(BacktestRun).where(
                BacktestRun.strategy_version_id == version.id,
                BacktestRun.source == source,
                BacktestRun.start_date == actual_start,
                BacktestRun.end_date == actual_end,
                BacktestRun.initial_capital == capital,
            )
        )
        .scalars()
        .first()
    )
    if existing is not None:
        settings = existing.settings_json or {}
        if period_label and not settings.get("period_label"):
            existing.settings_json = {**BACKTEST_ENGINE_SETTINGS, **settings, "period_label": period_label}
            session.flush()
        return existing

    try:
        result = run_core_leveraged_dip_buyer(prices, version.spec_json, initial_capital)
    except ValueError as exc:
        raise HTTPException(status_code=400, detail=str(exc)) from exc

    settings = {**BACKTEST_ENGINE_SETTINGS, "period_label": period_label or "Custom"}
    run = BacktestRun(
        strategy_version_id=version.id,
        name=strategy.name,
        source=source,
        start_date=date.fromisoformat(result["start"]),
        end_date=date.fromisoformat(result["end"]),
        initial_capital=capital,
        settings_json=settings,
        metrics_json=result["metrics"],
    )
    session.add(run)
    session.flush()

    session.add_all(
        [
            BacktestEquityPoint(
                run_id=run.id,
                price_date=date.fromisoformat(point["date"]),
                equity=Decimal(str(point["equity"])),
                cash=Decimal(str(point["cash"])),
                drawdown=Decimal(str(point["drawdown"])),
                gross_exposure=Decimal(str(point["gross_exposure"])),
                net_exposure=Decimal(str(point["net_exposure"])),
            )
            for point in result["equity_points"]
        ]
    )
    session.add_all(
        [
            BacktestTrade(
                run_id=run.id,
                trade_date=date.fromisoformat(trade["date"]),
                ticker=trade["ticker"],
                side=trade["side"],
                quantity=Decimal(str(trade["quantity"])),
                price=Decimal(str(trade["price"])),
                notional=Decimal(str(trade["notional"])),
                reason=trade["reason"],
            )
            for trade in result["trades"]
        ]
    )
    session.flush()
    return run


def payload_for_run_id(session, run_id: int) -> dict:
    run = session.get(BacktestRun, run_id)
    if run is None:
        raise HTTPException(status_code=404, detail="Backtest run not found.")
    version = session.get(StrategyVersion, run.strategy_version_id)
    points = (
        session.execute(
            select(BacktestEquityPoint)
            .where(BacktestEquityPoint.run_id == run_id)
            .order_by(BacktestEquityPoint.price_date)
        )
        .scalars()
        .all()
    )
    trades = (
        session.execute(select(BacktestTrade).where(BacktestTrade.run_id == run_id).order_by(BacktestTrade.trade_date, BacktestTrade.id))
        .scalars()
        .all()
    )
    return run_payload(run, points, trades, version.spec_json if version else {})


@app.post("/api/backtests/run")
def run_backtest(request: BacktestRequest) -> dict:
    try:
        spec = normalize_spec(request.spec)
    except ValueError as exc:
        raise HTTPException(status_code=400, detail=str(exc)) from exc

    ticker_list = required_tickers(spec)
    prices = common_prices_for_tickers(ticker_list, request.source, request.end)
    missing = [ticker for ticker in ticker_list if ticker not in prices.columns]
    if missing:
        raise HTTPException(status_code=404, detail=f"Missing price data for: {', '.join(missing)}")
    prices = slice_common_prices(prices, request.period_label, request.start, request.end)

    with session_scope() as session:
        strategy, version = get_or_create_strategy_version(session, request.name, request.description, spec)
        run = ensure_backtest_run(session, strategy, version, prices[ticker_list], request.source, request.initial_capital, request.period_label)
        return payload_for_run_id(session, run.id)


@app.post("/api/strategies/run-bundle")
def run_strategy_bundle(request: BacktestRequest) -> dict:
    try:
        spec = normalize_spec(request.spec)
    except ValueError as exc:
        raise HTTPException(status_code=400, detail=str(exc)) from exc

    ticker_list = required_tickers(spec)
    common_prices = common_prices_for_tickers(ticker_list, request.source, request.end)
    missing = [ticker for ticker in ticker_list if ticker not in common_prices.columns]
    if missing:
        raise HTTPException(status_code=404, detail=f"Missing price data for: {', '.join(missing)}")

    selected_label = request.period_label or ("Custom" if request.start or request.end else "Max")
    periods_to_build = DEFAULT_BACKTEST_PERIODS if request.build_default_periods else []
    selected_prices = slice_common_prices(common_prices, selected_label, request.start, request.end)

    with session_scope() as session:
        strategy, version = get_or_create_strategy_version(session, request.name, request.description, spec)
        built_runs: list[BacktestRun] = []
        for label, _years in periods_to_build:
            period_prices = slice_common_prices(common_prices, label, None, None)
            if not period_prices.empty:
                built_runs.append(ensure_backtest_run(session, strategy, version, period_prices[ticker_list], request.source, request.initial_capital, label))

        selected_run = ensure_backtest_run(
            session,
            strategy,
            version,
            selected_prices[ticker_list],
            request.source,
            request.initial_capital,
            selected_label,
        )
        if all(run.id != selected_run.id for run in built_runs):
            built_runs.append(selected_run)

        runs = (
            session.execute(select(BacktestRun).where(BacktestRun.strategy_version_id == version.id).order_by(desc(BacktestRun.created_at)))
            .scalars()
            .all()
        )
        return {
            "strategy": strategy_summary(version, strategy, runs),
            "selected_run": payload_for_run_id(session, selected_run.id),
            "built_runs": [run_summary(run) for run in built_runs],
        }


@app.post("/api/strategies/preview")
def preview_strategy(request: BacktestRequest) -> dict:
    try:
        spec = normalize_spec(request.spec)
    except ValueError as exc:
        raise HTTPException(status_code=400, detail=str(exc)) from exc

    ticker_list = required_tickers(spec)
    common_prices = common_prices_for_tickers(ticker_list, request.source, request.end)
    missing = [ticker for ticker in ticker_list if ticker not in common_prices.columns]
    if missing:
        raise HTTPException(status_code=404, detail=f"Missing price data for: {', '.join(missing)}")

    label = request.period_label or ("Custom" if request.start or request.end else "Max")
    period_prices = slice_common_prices(common_prices, label, request.start, request.end)
    period_prices = period_prices[ticker_list].sort_index().dropna()
    if period_prices.empty:
        raise HTTPException(status_code=400, detail="No shared trading dates are available for this strategy preview.")

    try:
        result = run_core_leveraged_dip_buyer(period_prices, spec, request.initial_capital)
    except ValueError as exc:
        raise HTTPException(status_code=400, detail=str(exc)) from exc

    return preview_payload(request.name, request.source, label, request.initial_capital, spec, result)


@app.get("/api/strategies")
def strategies(limit: int = 50) -> list[dict]:
    with session_scope() as session:
        rows = (
            session.execute(
                select(StrategyVersion, Strategy)
                .join(Strategy, Strategy.id == StrategyVersion.strategy_id)
                .order_by(desc(StrategyVersion.created_at))
                .limit(min(limit, 100))
            )
            .all()
        )
        payload = []
        for version, strategy in rows:
            runs = (
                session.execute(select(BacktestRun).where(BacktestRun.strategy_version_id == version.id).order_by(desc(BacktestRun.created_at)))
                .scalars()
                .all()
            )
            payload.append(strategy_summary(version, strategy, runs))
        return payload


@app.post("/api/strategies/{version_id}/run")
def run_strategy_period(version_id: int, request: BacktestRequest) -> dict:
    with session_scope() as session:
        version = session.get(StrategyVersion, version_id)
        if version is None:
            raise HTTPException(status_code=404, detail="Strategy not found.")
        strategy = session.get(Strategy, version.strategy_id)
        if strategy is None:
            raise HTTPException(status_code=404, detail="Strategy not found.")

        ticker_list = required_tickers(version.spec_json)
        common_prices = common_prices_for_tickers(ticker_list, request.source, request.end)
        missing = [ticker for ticker in ticker_list if ticker not in common_prices.columns]
        if missing:
            raise HTTPException(status_code=404, detail=f"Missing price data for: {', '.join(missing)}")
        label = request.period_label or ("Custom" if request.start or request.end else "Max")
        period_prices = slice_common_prices(common_prices, label, request.start, request.end)
        run = ensure_backtest_run(session, strategy, version, period_prices[ticker_list], request.source, request.initial_capital, label)
        return payload_for_run_id(session, run.id)


@app.delete("/api/strategies/{version_id}")
def delete_strategy(version_id: int) -> dict:
    with session_scope() as session:
        version = session.get(StrategyVersion, version_id)
        if version is None:
            raise HTTPException(status_code=404, detail="Strategy not found.")

        strategy_id = version.strategy_id
        run_ids = session.execute(select(BacktestRun.id).where(BacktestRun.strategy_version_id == version.id)).scalars().all()
        if run_ids:
            session.execute(delete(BacktestTrade).where(BacktestTrade.run_id.in_(run_ids)))
            session.execute(delete(BacktestEquityPoint).where(BacktestEquityPoint.run_id.in_(run_ids)))
            session.execute(delete(BacktestRun).where(BacktestRun.id.in_(run_ids)))
        session.delete(version)

        other_versions = session.execute(select(StrategyVersion.id).where(StrategyVersion.strategy_id == strategy_id, StrategyVersion.id != version_id)).first()
        if other_versions is None:
            strategy = session.get(Strategy, strategy_id)
            if strategy is not None:
                session.delete(strategy)

        return {"deleted": version_id, "runs_deleted": len(run_ids)}


@app.get("/api/backtests/runs")
def backtest_runs(limit: int = 20) -> list[dict]:
    with session_scope() as session:
        runs = session.execute(select(BacktestRun).order_by(desc(BacktestRun.created_at)).limit(min(limit, 100))).scalars().all()
        return [run_summary(run) for run in runs]


@app.get("/api/backtests/runs/{run_id}")
def backtest_run(run_id: int) -> dict:
    with session_scope() as session:
        return payload_for_run_id(session, run_id)


@app.delete("/api/backtests/runs/{run_id}")
def delete_backtest_run(run_id: int) -> dict:
    with session_scope() as session:
        run = session.get(BacktestRun, run_id)
        if run is None:
            raise HTTPException(status_code=404, detail="Backtest run not found.")

        version = session.get(StrategyVersion, run.strategy_version_id)
        strategy_id = version.strategy_id if version else None

        session.execute(delete(BacktestTrade).where(BacktestTrade.run_id == run_id))
        session.execute(delete(BacktestEquityPoint).where(BacktestEquityPoint.run_id == run_id))
        session.delete(run)

        if version is not None:
            other_runs = session.execute(
                select(BacktestRun.id).where(BacktestRun.strategy_version_id == version.id, BacktestRun.id != run_id)
            ).first()
            if other_runs is None:
                session.delete(version)

        if strategy_id is not None:
            other_versions = session.execute(select(StrategyVersion.id).where(StrategyVersion.strategy_id == strategy_id)).first()
            if other_versions is None:
                strategy = session.get(Strategy, strategy_id)
                if strategy is not None:
                    session.delete(strategy)

        return {"deleted": run_id}
