from __future__ import annotations

import argparse
import json
import math
from dataclasses import dataclass
from pathlib import Path
from typing import Dict, Iterable

import matplotlib.pyplot as plt
import numpy as np
import pandas as pd


BASE_DIR = Path(__file__).resolve().parent
DATA_DIR = BASE_DIR / "data"
RESULTS_DIR = BASE_DIR / "results"
CONFIG_PATH = BASE_DIR / "strategies.json"

TRADING_DAYS = 252


@dataclass(frozen=True)
class Strategy:
    name: str
    description: str
    weights: Dict[str, float]


def load_config(path: Path) -> dict:
    with path.open("r", encoding="utf-8") as f:
        return json.load(f)


def load_strategies(config: dict) -> list[Strategy]:
    strategies = []
    for raw in config["strategies"]:
        weights = {ticker.upper(): float(weight) for ticker, weight in raw["weights"].items()}
        total_weight = sum(weights.values())
        if not math.isclose(total_weight, 1.0, rel_tol=1e-6, abs_tol=1e-6):
            raise ValueError(f"{raw['name']} weights sum to {total_weight:.6f}, not 1.0")
        strategies.append(
            Strategy(
                name=raw["name"],
                description=raw.get("description", ""),
                weights=weights,
            )
        )
    return strategies


def all_tickers(strategies: Iterable[Strategy]) -> list[str]:
    tickers = sorted({ticker for strategy in strategies for ticker in strategy.weights})
    return tickers


def download_prices(tickers: list[str], start: str, end: str | None, force: bool = False) -> pd.DataFrame:
    DATA_DIR.mkdir(parents=True, exist_ok=True)
    cache_path = DATA_DIR / "adjusted_close.csv"
    if cache_path.exists() and not force:
        prices = pd.read_csv(cache_path, index_col=0, parse_dates=True)
        missing = [ticker for ticker in tickers if ticker not in prices.columns]
        if not missing:
            return prices[tickers].dropna(how="all")

    try:
        import yfinance as yf
    except ImportError as exc:
        raise SystemExit(
            "Missing dependency: yfinance. Install with `python3 -m pip install -r requirements.txt`."
        ) from exc

    raw = yf.download(
        tickers=tickers,
        start=start,
        end=end,
        auto_adjust=True,
        progress=False,
        group_by="column",
        threads=True,
    )
    if raw.empty:
        raise RuntimeError("No data downloaded from yfinance.")

    if isinstance(raw.columns, pd.MultiIndex):
        prices = raw["Close"].copy()
    else:
        prices = raw[["Close"]].copy()
        prices.columns = tickers

    prices = prices.sort_index()
    prices = prices.loc[:, tickers]
    prices.to_csv(cache_path)
    return prices.dropna(how="all")


def rebalance_mask(index: pd.DatetimeIndex, freq: str) -> pd.Series:
    periods = index.to_period(freq)
    return pd.Series(periods != periods.shift(1), index=index)


def run_rebalanced_portfolio(
    prices: pd.DataFrame,
    weights: Dict[str, float],
    initial_capital: float,
    rebalance_freq: str,
) -> pd.Series:
    tickers = list(weights.keys())
    strategy_prices = prices[tickers].dropna()
    returns = strategy_prices.pct_change().fillna(0.0)
    target_weights = pd.Series(weights, dtype=float)
    should_rebalance = rebalance_mask(strategy_prices.index, rebalance_freq)

    value = initial_capital
    current_weights = target_weights.copy()
    equity = []

    for date, daily_returns in returns.iterrows():
        if should_rebalance.loc[date]:
            current_weights = target_weights.copy()

        portfolio_return = float((current_weights * daily_returns).sum())
        value *= 1.0 + portfolio_return
        equity.append((date, value))

        grown_weights = current_weights * (1.0 + daily_returns)
        denominator = float(grown_weights.sum())
        if denominator > 0:
            current_weights = grown_weights / denominator

    return pd.Series(dict(equity), name="equity").sort_index()


def max_drawdown(equity: pd.Series) -> tuple[float, pd.Timestamp, pd.Timestamp]:
    running_max = equity.cummax()
    drawdown = equity / running_max - 1.0
    trough = drawdown.idxmin()
    peak = equity.loc[:trough].idxmax()
    return float(drawdown.min()), peak, trough


def longest_recovery_days(equity: pd.Series) -> int:
    running_max = equity.cummax()
    underwater = equity < running_max
    longest = 0
    current_start = None

    for date, is_underwater in underwater.items():
        if is_underwater and current_start is None:
            current_start = date
        elif not is_underwater and current_start is not None:
            longest = max(longest, (date - current_start).days)
            current_start = None

    if current_start is not None:
        longest = max(longest, (equity.index[-1] - current_start).days)
    return int(longest)


def annual_returns(equity: pd.Series) -> pd.Series:
    year_end = equity.resample("YE").last()
    year_start = equity.resample("YE").first()
    returns = year_end / year_start - 1.0
    returns.index = returns.index.year
    return returns


def calculate_metrics(name: str, equity: pd.Series) -> dict:
    daily_returns = equity.pct_change().dropna()
    years = (equity.index[-1] - equity.index[0]).days / 365.25
    total_return = equity.iloc[-1] / equity.iloc[0] - 1.0
    cagr = (equity.iloc[-1] / equity.iloc[0]) ** (1.0 / years) - 1.0 if years > 0 else np.nan
    volatility = daily_returns.std() * math.sqrt(TRADING_DAYS)
    sharpe = cagr / volatility if volatility > 0 else np.nan
    mdd, peak, trough = max_drawdown(equity)
    yearly = annual_returns(equity)

    return {
        "strategy": name,
        "start": equity.index[0].date().isoformat(),
        "end": equity.index[-1].date().isoformat(),
        "years": years,
        "final_value": equity.iloc[-1],
        "total_return": total_return,
        "cagr": cagr,
        "volatility": volatility,
        "sharpe_rf0": sharpe,
        "max_drawdown": mdd,
        "mdd_peak": peak.date().isoformat(),
        "mdd_trough": trough.date().isoformat(),
        "longest_recovery_days": longest_recovery_days(equity),
        "worst_year": yearly.min(),
        "worst_year_label": int(yearly.idxmin()),
        "best_year": yearly.max(),
        "best_year_label": int(yearly.idxmax()),
    }


def format_percent_columns(df: pd.DataFrame) -> pd.DataFrame:
    formatted = df.copy()
    for col in ["total_return", "cagr", "volatility", "sharpe_rf0", "max_drawdown", "worst_year", "best_year"]:
        if col in formatted.columns:
            if col == "sharpe_rf0":
                formatted[col] = formatted[col].map(lambda x: f"{x:.2f}")
            else:
                formatted[col] = formatted[col].map(lambda x: f"{x:.2%}")
    if "years" in formatted.columns:
        formatted["years"] = formatted["years"].map(lambda x: f"{x:.1f}")
    if "final_value" in formatted.columns:
        formatted["final_value"] = formatted["final_value"].map(lambda x: f"${x:,.0f}")
    return formatted


def save_plot(equity_curves: pd.DataFrame, output_path: Path) -> None:
    normalized = equity_curves / equity_curves.iloc[0]
    ax = normalized.plot(figsize=(11, 6), linewidth=1.8)
    ax.set_title("ETF Strategy Backtest: Growth of $1")
    ax.set_xlabel("")
    ax.set_ylabel("Growth multiple")
    ax.grid(True, alpha=0.25)
    plt.tight_layout()
    plt.savefig(output_path, dpi=180)
    plt.close()


def summarize_curves(equity_curves: pd.DataFrame, initial_capital: float | None = None) -> pd.DataFrame:
    metrics = []
    for name in equity_curves.columns:
        equity = equity_curves[name].dropna()
        if initial_capital is not None and len(equity) > 0:
            equity = equity / equity.iloc[0] * initial_capital
        if len(equity) > 1:
            metrics.append(calculate_metrics(name, equity))
    return pd.DataFrame(metrics).sort_values("cagr", ascending=False)


def main() -> None:
    parser = argparse.ArgumentParser(description="Basic ETF strategy backtester")
    parser.add_argument("--config", type=Path, default=CONFIG_PATH)
    parser.add_argument("--force-download", action="store_true")
    args = parser.parse_args()

    config = load_config(args.config)
    strategies = load_strategies(config)
    tickers = all_tickers(strategies)

    RESULTS_DIR.mkdir(parents=True, exist_ok=True)
    prices = download_prices(
        tickers=tickers,
        start=config.get("start_date", "1999-01-01"),
        end=config.get("end_date"),
        force=args.force_download,
    )

    curves = {}
    metrics = []
    annual = {}

    for strategy in strategies:
        equity = run_rebalanced_portfolio(
            prices=prices,
            weights=strategy.weights,
            initial_capital=float(config.get("initial_capital", 10000)),
            rebalance_freq=config.get("rebalance", "M"),
        )
        curves[strategy.name] = equity
        metrics.append(calculate_metrics(strategy.name, equity))
        annual[strategy.name] = annual_returns(equity)

    equity_curves = pd.DataFrame(curves).dropna(how="all")
    summary = pd.DataFrame(metrics).sort_values("cagr", ascending=False)
    annual_df = pd.DataFrame(annual)
    common_curves = equity_curves.dropna()
    initial_capital = float(config.get("initial_capital", 10000))
    common_summary = summarize_curves(common_curves, initial_capital=initial_capital)
    common_curves_rebased = common_curves.divide(common_curves.iloc[0]).multiply(initial_capital)

    equity_curves.to_csv(RESULTS_DIR / "equity_curves.csv")
    summary.to_csv(RESULTS_DIR / "summary.csv", index=False)
    common_curves_rebased.to_csv(RESULTS_DIR / "equity_curves_common_period.csv")
    common_summary.to_csv(RESULTS_DIR / "summary_common_period.csv", index=False)
    annual_df.to_csv(RESULTS_DIR / "annual_returns.csv")
    save_plot(common_curves_rebased, RESULTS_DIR / "equity_curves_common_period.png")

    print("\nSummary by each strategy's available history")
    print(format_percent_columns(summary).to_string(index=False))
    print("\nSummary over common comparison period")
    print(format_percent_columns(common_summary).to_string(index=False))
    print(f"\nSaved results to: {RESULTS_DIR}")


if __name__ == "__main__":
    main()
