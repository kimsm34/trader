from __future__ import annotations

import math
from datetime import date
from typing import Optional

import numpy as np
import pandas as pd

TRADING_DAYS = 252


def max_drawdown(values: pd.Series) -> float:
    running_max = values.cummax()
    drawdown = values / running_max - 1.0
    return float(drawdown.min())


def cagr(values: pd.Series) -> float:
    if len(values) < 2:
        return float("nan")
    years = (values.index[-1] - values.index[0]).days / 365.25
    if years <= 0:
        return float("nan")
    return float((values.iloc[-1] / values.iloc[0]) ** (1.0 / years) - 1.0)


def volatility(values: pd.Series) -> float:
    returns = values.pct_change().dropna()
    if returns.empty:
        return float("nan")
    return float(returns.std() * math.sqrt(TRADING_DAYS))


def arithmetic_mean_return(values: pd.Series) -> float:
    returns = values.pct_change().dropna()
    if returns.empty:
        return float("nan")
    return float(returns.mean() * TRADING_DAYS)


def normalize_prices(prices: pd.DataFrame, base: float = 100.0) -> pd.DataFrame:
    return prices.divide(prices.iloc[0]).multiply(base)


def compare_payload(
    raw_prices: pd.DataFrame,
    tickers: list[str],
    start: Optional[date],
    end: Optional[date],
    normalize: float,
    common_period: bool,
) -> dict:
    if raw_prices.empty:
        return {
            "tickers": tickers,
            "start": None,
            "end": None,
            "series": [],
            "metrics": {},
            "common_period": common_period,
        }

    prices = raw_prices.sort_index()
    if start is not None:
        prices = prices.loc[prices.index.date >= start]
    if end is not None:
        prices = prices.loc[prices.index.date <= end]
    prices = prices[tickers]
    prices = prices.dropna(how="all")
    prices = prices.dropna() if common_period else prices

    if prices.empty:
        return {
            "tickers": tickers,
            "start": None,
            "end": None,
            "series": [],
            "metrics": {},
            "common_period": common_period,
        }

    normalized = normalize_prices(prices, normalize)
    normalized = normalized.replace([np.inf, -np.inf], np.nan)

    series = []
    for idx, row in normalized.iterrows():
        point = {"date": idx.date().isoformat()}
        for ticker in tickers:
            value = row.get(ticker)
            point[ticker] = None if pd.isna(value) else round(float(value), 4)
        series.append(point)

    metrics = {}
    for ticker in tickers:
        ticker_prices = prices[ticker].dropna()
        if len(ticker_prices) < 2:
            continue
        ticker_cagr = cagr(ticker_prices)
        avg_return = arithmetic_mean_return(ticker_prices)
        metrics[ticker] = {
            "start_price": round(float(ticker_prices.iloc[0]), 4),
            "end_price": round(float(ticker_prices.iloc[-1]), 4),
            "final_multiple": round(float(ticker_prices.iloc[-1] / ticker_prices.iloc[0]), 4),
            "total_return": round(float(ticker_prices.iloc[-1] / ticker_prices.iloc[0] - 1.0), 6),
            "cagr": round(ticker_cagr, 6),
            "avg_return": round(avg_return, 6),
            "vol_drag": round(avg_return - ticker_cagr, 6),
            "mdd": round(max_drawdown(ticker_prices), 6),
            "volatility": round(volatility(ticker_prices), 6),
        }

    return {
        "tickers": tickers,
        "start": prices.index[0].date().isoformat(),
        "end": prices.index[-1].date().isoformat(),
        "series": series,
        "metrics": metrics,
        "common_period": common_period,
    }
