from __future__ import annotations

from copy import deepcopy
from typing import Any

import pandas as pd

from .analytics import arithmetic_mean_return, cagr, max_drawdown, volatility


DEFAULT_DIP_BUYER_SPEC: dict[str, Any] = {
    "template": "core_leveraged_dip_buyer",
    "name": "QQQ 70/30 + QLD dip buyer",
    "base_portfolio": [
        {"ticker": "QQQ", "target_weight": 0.7},
        {"ticker": "BIL", "target_weight": 0.3},
    ],
    "signal_ticker": "QQQ",
    "buy_ticker": "QLD",
    "defensive_ticker": "BIL",
    "drawdown_trigger_pct": 0.05,
    "tranche_step_pct": 0.05,
    "tranche_pct": 0.05,
    "max_buy_weight": 0.3,
    "sell_rebound_pct": 0.1,
    "sell_on_recover_peak": True,
    "rebalance_on_exit": True,
    "funding_rule": "reserve_only",
    "reentry_rule": "new_high",
}


def normalize_spec(spec: dict[str, Any]) -> dict[str, Any]:
    merged = deepcopy(DEFAULT_DIP_BUYER_SPEC)
    merged.update(spec or {})
    merged["template"] = "core_leveraged_dip_buyer"
    merged["base_portfolio"] = spec.get("base_portfolio", merged["base_portfolio"]) if spec else merged["base_portfolio"]

    total_weight = sum(float(item["target_weight"]) for item in merged["base_portfolio"])
    if total_weight <= 0:
        raise ValueError("Base portfolio weights must be positive.")
    for item in merged["base_portfolio"]:
        item["ticker"] = str(item["ticker"]).upper()
        item["target_weight"] = float(item["target_weight"]) / total_weight

    for key in ["signal_ticker", "buy_ticker", "defensive_ticker"]:
        merged[key] = str(merged[key]).upper()

    for key in ["drawdown_trigger_pct", "tranche_step_pct", "tranche_pct", "max_buy_weight", "sell_rebound_pct"]:
        merged[key] = max(0.0, float(merged[key]))

    if merged.get("funding_rule") not in {"reserve_only", "reserve_then_core"}:
        raise ValueError("Funding rule must be reserve_only or reserve_then_core.")
    if merged.get("reentry_rule") not in {"new_high", "immediate"}:
        raise ValueError("Re-entry rule must be new_high or immediate.")

    if merged["drawdown_trigger_pct"] <= 0:
        raise ValueError("Drawdown trigger must be greater than 0.")
    if merged["tranche_pct"] <= 0:
        raise ValueError("Tranche size must be greater than 0.")
    if merged["max_buy_weight"] <= 0:
        raise ValueError("Max buy weight must be greater than 0.")
    if merged["tranche_step_pct"] <= 0:
        merged["tranche_step_pct"] = merged["drawdown_trigger_pct"]

    return merged


def required_tickers(spec: dict[str, Any]) -> list[str]:
    tickers = {item["ticker"] for item in spec["base_portfolio"]}
    tickers.add(spec["signal_ticker"])
    tickers.add(spec["buy_ticker"])
    tickers.add(spec["defensive_ticker"])
    return sorted(tickers)


def run_core_leveraged_dip_buyer(prices: pd.DataFrame, spec: dict[str, Any], initial_capital: float) -> dict[str, Any]:
    if prices.empty:
        raise ValueError("No price data is available for the selected strategy.")

    prices = prices.sort_index().dropna()
    if prices.empty:
        raise ValueError("Strategy tickers do not share a common price history for this period.")

    holdings = {ticker: 0.0 for ticker in prices.columns}
    cash = 0.0
    base_weights = {item["ticker"]: float(item["target_weight"]) for item in spec["base_portfolio"]}
    buy_ticker = spec["buy_ticker"]
    signal_ticker = spec["signal_ticker"]
    defensive_ticker = spec["defensive_ticker"]
    funding_rule = spec["funding_rule"]
    reentry_rule = spec["reentry_rule"]
    trades: list[dict[str, Any]] = []

    first_prices = prices.iloc[0]
    for ticker, weight in base_weights.items():
        target_value = initial_capital * weight
        holdings[ticker] = target_value / float(first_prices[ticker])

    def equity_at(row: pd.Series) -> float:
        return cash + sum(holdings.get(ticker, 0.0) * float(row[ticker]) for ticker in prices.columns)

    def position_value(ticker: str, row: pd.Series) -> float:
        return holdings.get(ticker, 0.0) * float(row[ticker])

    def record_trade(trade_date, ticker: str, side: str, quantity: float, price: float, reason: str) -> None:
        if quantity <= 0:
            return
        trades.append(
            {
                "date": trade_date.date().isoformat(),
                "ticker": ticker,
                "side": side,
                "quantity": round(quantity, 8),
                "price": round(price, 6),
                "notional": round(quantity * price, 6),
                "reason": reason,
            }
        )

    def sell_for_cash(row: pd.Series, trade_date, needed: float, reason: str) -> float:
        nonlocal cash
        remaining = needed
        funding_order = [defensive_ticker]
        if funding_rule == "reserve_then_core":
            funding_order += [ticker for ticker in base_weights if ticker != defensive_ticker]
        for ticker in funding_order:
            if remaining <= 1e-9:
                break
            price = float(row[ticker])
            available_value = holdings.get(ticker, 0.0) * price
            if available_value <= 0:
                continue
            sell_value = min(available_value, remaining)
            quantity = sell_value / price
            holdings[ticker] = holdings.get(ticker, 0.0) - quantity
            cash += sell_value
            remaining -= sell_value
            record_trade(trade_date, ticker, "SELL", quantity, price, reason)
        return needed - remaining

    def buy_with_cash(row: pd.Series, trade_date, ticker: str, notional: float, reason: str) -> float:
        nonlocal cash
        if notional <= 0:
            return 0.0
        if cash < notional:
            sell_for_cash(row, trade_date, notional - cash, reason)
        spend = min(cash, notional)
        if spend <= 1e-9:
            return 0.0
        price = float(row[ticker])
        quantity = spend / price
        holdings[ticker] = holdings.get(ticker, 0.0) + quantity
        cash -= spend
        record_trade(trade_date, ticker, "BUY", quantity, price, reason)
        return spend

    def rebalance_to_base(row: pd.Series, trade_date, reason: str) -> None:
        nonlocal cash
        for ticker, quantity in list(holdings.items()):
            if quantity <= 1e-9:
                holdings[ticker] = 0.0
                continue
            price = float(row[ticker])
            cash += quantity * price
            record_trade(trade_date, ticker, "SELL", quantity, price, reason)
            holdings[ticker] = 0.0

        total = cash
        for ticker, weight in base_weights.items():
            target_value = total * weight
            price = float(row[ticker])
            quantity = target_value / price
            holdings[ticker] = quantity
            cash -= target_value
            record_trade(trade_date, ticker, "BUY", quantity, price, reason)

    peak = float(first_prices[signal_ticker])
    trough_since_entry = peak
    active = False
    can_enter = True
    next_trigger = spec["drawdown_trigger_pct"]
    equity_points: list[dict[str, Any]] = []
    equity_peak = initial_capital

    for trade_date, row in prices.iterrows():
        signal_price = float(row[signal_ticker])
        prior_peak = peak
        drawdown_from_peak = signal_price / prior_peak - 1.0 if prior_peak > 0 else 0.0
        exited_today = False

        if active:
            trough_since_entry = min(trough_since_entry, signal_price)
            rebound = signal_price / trough_since_entry - 1.0 if trough_since_entry > 0 else 0.0
            recovered_peak = bool(spec["sell_on_recover_peak"]) and signal_price >= prior_peak
            if position_value(buy_ticker, row) > 0 and (rebound >= spec["sell_rebound_pct"] or recovered_peak):
                if spec["rebalance_on_exit"]:
                    rebalance_to_base(row, trade_date, "exit leveraged tranche and rebalance to base")
                else:
                    quantity = holdings.get(buy_ticker, 0.0)
                    price = float(row[buy_ticker])
                    cash += quantity * price
                    holdings[buy_ticker] = 0.0
                    record_trade(trade_date, buy_ticker, "SELL", quantity, price, "exit leveraged tranche")
                active = False
                can_enter = reentry_rule != "new_high"
                next_trigger = spec["drawdown_trigger_pct"]
                trough_since_entry = signal_price
                exited_today = True

        if signal_price > peak:
            peak = signal_price
            can_enter = True
            if not active:
                trough_since_entry = signal_price

        current_equity = equity_at(row)
        while can_enter and not exited_today and drawdown_from_peak <= -next_trigger:
            leveraged_value = position_value(buy_ticker, row)
            max_value = current_equity * spec["max_buy_weight"]
            tranche_value = current_equity * spec["tranche_pct"]
            buy_value = min(tranche_value, max_value - leveraged_value)
            if buy_value <= current_equity * 0.0001:
                break
            active = True
            trough_since_entry = min(trough_since_entry, signal_price)
            spent = buy_with_cash(row, trade_date, buy_ticker, buy_value, f"drawdown reached {next_trigger:.1%}")
            if spent <= 0:
                break
            current_equity = equity_at(row)
            next_trigger += spec["tranche_step_pct"]

        equity = equity_at(row)
        equity_peak = max(equity_peak, equity)
        drawdown = equity / equity_peak - 1.0 if equity_peak > 0 else 0.0
        gross_exposure = sum(max(position_value(ticker, row), 0.0) for ticker in prices.columns) / equity if equity > 0 else 0.0

        equity_points.append(
            {
                "date": trade_date.date().isoformat(),
                "equity": round(equity, 6),
                "cash": round(cash, 6),
                "drawdown": round(drawdown, 6),
                "gross_exposure": round(gross_exposure, 6),
                "net_exposure": round(gross_exposure, 6),
            }
        )

    equity_series = pd.Series(
        [point["equity"] for point in equity_points],
        index=pd.to_datetime([point["date"] for point in equity_points]),
        dtype="float64",
    )
    metrics = {
        "start_value": round(float(equity_series.iloc[0]), 6),
        "end_value": round(float(equity_series.iloc[-1]), 6),
        "final_multiple": round(float(equity_series.iloc[-1] / equity_series.iloc[0]), 4),
        "total_return": round(float(equity_series.iloc[-1] / equity_series.iloc[0] - 1.0), 6),
        "cagr": round(cagr(equity_series), 6),
        "avg_return": round(arithmetic_mean_return(equity_series), 6),
        "vol_drag": round(arithmetic_mean_return(equity_series) - cagr(equity_series), 6),
        "mdd": round(max_drawdown(equity_series), 6),
        "volatility": round(volatility(equity_series), 6),
        "trade_count": len(trades),
    }
    normalized = [
        {"date": point["date"], "strategy": round(point["equity"] / equity_points[0]["equity"] * 100.0, 4)}
        for point in equity_points
    ]
    return {
        "start": equity_points[0]["date"],
        "end": equity_points[-1]["date"],
        "series": normalized,
        "equity_points": equity_points,
        "trades": trades,
        "metrics": metrics,
    }
