import { useEffect, useMemo, useRef, useState } from "react";
import {
  CartesianGrid,
  ComposedChart,
  Legend,
  Line,
  ResponsiveContainer,
  Tooltip,
  XAxis,
  YAxis
} from "recharts";
import { ChevronDown, RefreshCw, Search, SlidersHorizontal, Trash2 } from "lucide-react";

type Instrument = {
  ticker: string;
  name: string | null;
  category: string | null;
  first_date?: string | null;
  last_date?: string | null;
  row_count?: number;
};

type Metric = {
  start_price: number;
  end_price: number;
  final_multiple: number;
  total_return: number;
  cagr: number;
  avg_return: number;
  vol_drag: number;
  mdd: number;
  volatility: number;
};

type CompareResponse = {
  tickers: string[];
  start: string | null;
  end: string | null;
  series: Array<Record<string, number | string | null>>;
  metrics: Record<string, Metric>;
  common_period: boolean;
};

type BacktestRun = {
  id: number | string;
  name: string;
  start: string;
  end: string;
  period_label?: string | null;
  strategy_version_id?: number | null;
  initial_capital: number;
  metrics: Metric & { trade_count?: number; start_value?: number; end_value?: number };
  series?: Array<{ date: string; strategy: number }>;
  trades?: BacktestTrade[];
  is_preview?: boolean;
};

type StrategyItem = {
  id: number;
  strategy_id: number;
  name: string;
  description?: string | null;
  spec: Record<string, unknown>;
  spec_hash: string;
  latest_run?: BacktestRun | null;
  runs?: BacktestRun[];
};

type StrategyBundleResponse = {
  strategy: StrategyItem;
  selected_run: BacktestRun;
  built_runs: BacktestRun[];
};

type BacktestTrade = {
  id: number | string;
  date: string;
  ticker: string;
  side: string;
  quantity: number;
  price: number;
  notional: number;
  reason: string;
};

type TradeMarker = BacktestTrade & {
  runId: number | string;
  runName: string;
  value: number;
};

type ChartRow = {
  date: string;
  __tradeMarkers?: TradeMarker[];
  [key: string]: string | number | null | TradeMarker[] | undefined;
};

const FALLBACK_INSTRUMENTS: Instrument[] = [
  { ticker: "SPY", name: "SPDR S&P 500 ETF Trust", category: "Broad Market" },
  { ticker: "VTI", name: "Vanguard Total Stock Market ETF", category: "Total Market" },
  { ticker: "ITOT", name: "iShares Core S&P Total U.S. Stock Market ETF", category: "Total Market" },
  { ticker: "VOO", name: "Vanguard S&P 500 ETF", category: "S&P 500" },
  { ticker: "IVV", name: "iShares Core S&P 500 ETF", category: "S&P 500" },
  { ticker: "SPLG", name: "SPDR Portfolio S&P 500 ETF", category: "S&P 500" },
  { ticker: "RSP", name: "Invesco S&P 500 Equal Weight ETF", category: "S&P 500" },
  { ticker: "SSO", name: "ProShares Ultra S&P500", category: "2x Leveraged" },
  { ticker: "UPRO", name: "ProShares UltraPro S&P500", category: "3x Leveraged" },
  { ticker: "SPXL", name: "Direxion Daily S&P 500 Bull 3X Shares", category: "3x Leveraged" },
  { ticker: "IWM", name: "iShares Russell 2000 ETF", category: "Small Cap" },
  { ticker: "VTWO", name: "Vanguard Russell 2000 ETF", category: "Small Cap" },
  { ticker: "UWM", name: "ProShares Ultra Russell2000", category: "2x Leveraged" },
  { ticker: "TNA", name: "Direxion Daily Small Cap Bull 3X Shares", category: "3x Leveraged" },
  { ticker: "QQQ", name: "Invesco QQQ Trust", category: "Nasdaq 100" },
  { ticker: "QQQM", name: "Invesco NASDAQ 100 ETF", category: "Nasdaq 100" },
  { ticker: "XLK", name: "Technology Select Sector SPDR Fund", category: "Technology" },
  { ticker: "VGT", name: "Vanguard Information Technology ETF", category: "Technology" },
  { ticker: "SMH", name: "VanEck Semiconductor ETF", category: "Semiconductor" },
  { ticker: "SOXX", name: "iShares Semiconductor ETF", category: "Semiconductor" },
  { ticker: "USD", name: "ProShares Ultra Semiconductors", category: "2x Leveraged" },
  { ticker: "SOXL", name: "Direxion Daily Semiconductor Bull 3X Shares", category: "3x Leveraged" },
  { ticker: "QLD", name: "ProShares Ultra QQQ", category: "2x Leveraged" },
  { ticker: "TQQQ", name: "ProShares UltraPro QQQ", category: "3x Leveraged" },
  { ticker: "BIL", name: "SPDR Bloomberg 1-3 Month T-Bill ETF", category: "Cash" },
  { ticker: "SGOV", name: "iShares 0-3 Month Treasury Bond ETF", category: "Cash" },
  { ticker: "SCHD", name: "Schwab US Dividend Equity ETF", category: "Dividend" }
];

const PERIODS = [
  { label: "1Y", years: 1 },
  { label: "3Y", years: 3 },
  { label: "5Y", years: 5 },
  { label: "10Y", years: 10 },
  { label: "Max", years: null }
];

const TICKER_FILTERS = [
  { label: "All", value: "all" },
  { label: "Broad", value: "broad" },
  { label: "S&P 500", value: "sp500" },
  { label: "Nasdaq", value: "nasdaq" },
  { label: "Small Cap", value: "smallcap" },
  { label: "Tech", value: "tech" },
  { label: "Semi", value: "semi" },
  { label: "Leveraged", value: "leveraged" },
  { label: "Cash", value: "cash" }
] as const;

type TickerFilter = (typeof TICKER_FILTERS)[number]["value"];

const COLORS = ["#2563eb", "#059669", "#d97706", "#dc2626", "#7c3aed", "#0891b2", "#4b5563", "#be123c"];
const TRADE_MARKER_OFFSET = 3;

type MetricHelpKey = "ticker" | "cagr" | "avgReturn" | "drag" | "mdd" | "volatility" | "total" | "multiple";

const METRIC_HELP: Record<MetricHelpKey, { label: string; title: string; body: string; read: string }> = {
  ticker: {
    label: "Ticker",
    title: "Ticker",
    body: "The short market symbol for an ETF or stock. QQQ, SPY, and SMH are tickers.",
    read: "Use it as the asset identifier."
  },
  cagr: {
    label: "CAGR",
    title: "Compound Annual Growth Rate",
    body: "The average annual growth rate after compounding. It smooths the full period into one yearly number.",
    read: "Higher is better, but only if the drawdown is still tolerable."
  },
  avgReturn: {
    label: "Avg Return",
    title: "Arithmetic Average Return",
    body: "Daily returns averaged and annualized. It shows the average return before compounding effects.",
    read: "Compare it with CAGR to see how much volatility reduced compounding."
  },
  drag: {
    label: "Drag",
    title: "Volatility Drag",
    body: "The gap between Avg Return and CAGR. A larger gap means compounding was hurt more by choppy returns.",
    read: "Lower is generally better for the same CAGR."
  },
  mdd: {
    label: "MDD",
    title: "Maximum Drawdown",
    body: "The worst peak-to-trough drop during the selected period. A -35% MDD means the asset fell 35% from a prior high before recovering.",
    read: "Closer to 0 is safer. Big negative numbers test whether you can actually hold the strategy."
  },
  volatility: {
    label: "Volatility",
    title: "Volatility",
    body: "How much the asset's returns tend to swing around. This is annualized from daily returns.",
    read: "Higher volatility means a bumpier ride, even if long-term return is high."
  },
  total: {
    label: "Total",
    title: "Total Return",
    body: "The full return over the selected period from start to end, using adjusted close data.",
    read: "Good for period comparison, but it depends heavily on the chosen start date."
  },
  multiple: {
    label: "Multiple",
    title: "Ending Multiple",
    body: "How many times the starting value became. 4.25x means $1 grew to $4.25.",
    read: "Same idea as total return, shown as a growth multiple."
  }
};

const METRIC_COLUMNS: MetricHelpKey[] = ["ticker", "cagr", "avgReturn", "drag", "mdd", "volatility", "total", "multiple"];

const ETF_DETAILS: Record<string, { description: string; exposure: string; leverage?: string }> = {
  SPY: {
    description: "Tracks the S&P 500 and works as the broad US equity benchmark.",
    exposure: "Large-cap US market"
  },
  VTI: {
    description: "Tracks nearly the whole US equity market, including large, mid, small, and micro-cap stocks.",
    exposure: "Total US stock market"
  },
  ITOT: {
    description: "Broad US total-market ETF used as a simple benchmark for overall US equity exposure.",
    exposure: "Total US stock market"
  },
  VOO: {
    description: "Low-cost Vanguard ETF tracking the S&P 500, commonly used as a core US large-cap holding.",
    exposure: "S&P 500"
  },
  IVV: {
    description: "iShares core S&P 500 ETF with broad US large-cap exposure and deep liquidity.",
    exposure: "S&P 500"
  },
  SPLG: {
    description: "SPDR's lower share-price S&P 500 ETF, useful for the same broad index exposure with smaller position sizes.",
    exposure: "S&P 500"
  },
  RSP: {
    description: "Tracks the S&P 500 on an equal-weight basis, reducing mega-cap concentration compared with market-cap weighting.",
    exposure: "S&P 500 equal weight"
  },
  SSO: {
    description: "Seeks 2x the daily return of the S&P 500. Best treated as tactical daily leverage because compounding depends on the path.",
    exposure: "S&P 500 daily leverage",
    leverage: "2x"
  },
  UPRO: {
    description: "Seeks 3x the daily return of the S&P 500. It can recover violently, but drawdowns can also be severe.",
    exposure: "S&P 500 daily leverage",
    leverage: "3x"
  },
  SPXL: {
    description: "Seeks 3x the daily return of the S&P 500. Similar role to UPRO, useful for provider comparison.",
    exposure: "S&P 500 daily leverage",
    leverage: "3x"
  },
  IWM: {
    description: "Tracks the Russell 2000 and represents smaller US companies with higher economic sensitivity.",
    exposure: "US small caps"
  },
  VTWO: {
    description: "Vanguard ETF tracking the Russell 2000, another core small-cap benchmark.",
    exposure: "US small caps"
  },
  UWM: {
    description: "Seeks 2x the daily return of the Russell 2000. Small-cap leverage can be especially volatile.",
    exposure: "Russell 2000 daily leverage",
    leverage: "2x"
  },
  TNA: {
    description: "Seeks 3x daily small-cap exposure. High beta and drawdown risk make it mostly a tactical comparison asset.",
    exposure: "Russell 2000 daily leverage",
    leverage: "3x"
  },
  QQQ: {
    description: "Tracks the Nasdaq-100, with heavy exposure to large technology and growth companies.",
    exposure: "Nasdaq 100"
  },
  QQQM: {
    description: "Tracks the Nasdaq-100 like QQQ, with a long-term holding profile and lower expense focus.",
    exposure: "Nasdaq 100"
  },
  XLK: {
    description: "Technology sector ETF covering software, hardware, semiconductors, and IT services inside the S&P 500.",
    exposure: "US technology sector"
  },
  VGT: {
    description: "Broad information technology ETF with a wider technology basket than XLK.",
    exposure: "US information technology"
  },
  SMH: {
    description: "Semiconductor-focused ETF led by major chip designers, foundries, and equipment makers.",
    exposure: "Global semiconductors"
  },
  SOXX: {
    description: "Semiconductor ETF tracking a concentrated basket of US-listed chip companies.",
    exposure: "US-listed semiconductors"
  },
  USD: {
    description: "Seeks 2x the daily return of a semiconductor index. Useful for testing moderate semiconductor leverage.",
    exposure: "Semiconductor daily leverage",
    leverage: "2x"
  },
  SOXL: {
    description: "Seeks 3x daily semiconductor exposure. Very high volatility and path dependency.",
    exposure: "Semiconductor daily leverage",
    leverage: "3x"
  },
  QLD: {
    description: "Seeks 2x the daily return of the Nasdaq-100. Intended for tactical exposure, not simple long-term 2x compounding.",
    exposure: "Nasdaq 100 daily leverage",
    leverage: "2x"
  },
  TQQQ: {
    description: "Seeks 3x the daily return of the Nasdaq-100. High path dependency and drawdown risk.",
    exposure: "Nasdaq 100 daily leverage",
    leverage: "3x"
  },
  BIL: {
    description: "Short-term US Treasury bill ETF often used as a cash-like parking asset.",
    exposure: "1-3 month T-bills"
  },
  SGOV: {
    description: "Ultra-short US Treasury ETF used for cash-like exposure with Treasury bill yield.",
    exposure: "0-3 month Treasuries"
  },
  SCHD: {
    description: "Dividend equity ETF focused on profitable US companies with durable dividend characteristics.",
    exposure: "US dividend equity"
  }
};

function dateYearsAgo(years: number): string {
  const date = new Date();
  date.setFullYear(date.getFullYear() - years);
  return date.toISOString().slice(0, 10);
}

function formatPercent(value?: number): string {
  if (value === undefined || Number.isNaN(value)) return "-";
  return `${(value * 100).toFixed(2)}%`;
}

function formatMultiple(value?: number): string {
  if (value === undefined || Number.isNaN(value)) return "-";
  return `${value.toFixed(2)}x`;
}

function formatMoney(value?: number): string {
  if (value === undefined || Number.isNaN(value)) return "-";
  return `$${Math.round(value).toLocaleString()}`;
}

function compactDate(value: string): string {
  return value.slice(2);
}

function TradeMarkerDot(props: { cx?: number; cy?: number; side: "BUY" | "SELL" }) {
  const { cx, cy, side } = props;
  if (cx === undefined || cy === undefined) return null;

  const isBuy = side === "BUY";
  const fill = isBuy ? "#059669" : "#dc2626";
  const direction = isBuy ? -1 : 1;

  return (
    <g>
      <circle cx={cx} cy={cy} r={6} fill="#ffffff" stroke={fill} strokeWidth={2.5} />
      <path
        d={`M ${cx - 4} ${cy + direction * 2} L ${cx} ${cy - direction * 4} L ${cx + 4} ${cy + direction * 2} Z`}
        fill={fill}
      />
    </g>
  );
}

function ChartTooltip(props: { active?: boolean; label?: string; payload?: Array<any> }) {
  const { active, label, payload } = props;
  if (!active || !payload?.length) return null;

  const rowPayload = payload.find((item) => item?.payload?.__tradeMarkers)?.payload;
  const markerPayloads = payload
    .map((item) => item?.payload)
    .filter((item): item is TradeMarker => item?.runId !== undefined && item?.ticker !== undefined);
  const trades: TradeMarker[] = rowPayload?.__tradeMarkers || markerPayloads;
  const seenTrades = new Set<string>();
  const uniqueTrades = trades.filter((trade) => {
    const key = `${trade.runId}-${trade.id}`;
    if (seenTrades.has(key)) return false;
    seenTrades.add(key);
    return true;
  });
  const seriesItems = payload.filter((item) => {
    const key = String(item?.dataKey || "");
    return typeof item?.value === "number" && key !== "value" && !key.startsWith("__");
  });

  return (
    <div className="chart-tooltip">
      <div className="tooltip-date">Date: {label}</div>
      {seriesItems.map((item) => (
        <div className="tooltip-line" key={`${item.dataKey}-${item.name}`}>
          <span style={{ color: item.color }}>{item.name}</span>
          <strong>{Number(item.value).toFixed(2)}</strong>
        </div>
      ))}
      {uniqueTrades.length > 0 && (
        <div className="tooltip-trades">
          <div className="tooltip-trade-title">Trades</div>
          {uniqueTrades.map((trade) => (
            <div className="tooltip-trade" key={`${trade.runId}-${trade.id}`}>
              <span className={trade.side === "BUY" ? "trade-buy" : "trade-sell"}>{trade.side}</span>
              <span>{trade.ticker}</span>
              <span>{formatMoney(trade.notional)}</span>
              <small>{trade.reason}</small>
            </div>
          ))}
        </div>
      )}
    </div>
  );
}

function matchesTickerFilter(item: Instrument, filterValue: TickerFilter): boolean {
  const text = `${item.ticker} ${item.name || ""} ${item.category || ""}`.toLowerCase();
  if (filterValue === "all") return true;
  if (filterValue === "broad") return text.includes("broad") || text.includes("total market") || text.includes("dividend");
  if (filterValue === "sp500") return text.includes("s&p 500") || text.includes("s&p500") || /^(SPY|VOO|IVV|SPLG|RSP|SSO|UPRO|SPXL)$/.test(item.ticker);
  if (filterValue === "nasdaq") return text.includes("nasdaq") || /^(QQQ|QQQM|QLD|TQQQ)$/.test(item.ticker);
  if (filterValue === "smallcap") return text.includes("small cap") || text.includes("russell 2000") || /^(IWM|VTWO|UWM|TNA)$/.test(item.ticker);
  if (filterValue === "tech") return text.includes("technology") || text.includes("information technology");
  if (filterValue === "semi") return text.includes("semi") || /^(SMH|SOXX|USD|SOXL)$/.test(item.ticker);
  if (filterValue === "leveraged") return text.includes("leveraged") || /^(SSO|UPRO|SPXL|UWM|TNA|QLD|TQQQ|USD|SOXL)$/.test(item.ticker);
  if (filterValue === "cash") return text.includes("cash") || text.includes("treasury") || text.includes("t-bill");
  return true;
}

export function App() {
  const [instruments, setInstruments] = useState<Instrument[]>(FALLBACK_INSTRUMENTS);
  const [selected, setSelected] = useState<string[]>(["SPY", "QQQ", "SMH"]);
  const [period, setPeriod] = useState("10Y");
  const [customStart, setCustomStart] = useState("");
  const [customEnd, setCustomEnd] = useState("");
  const [source] = useState("yfinance");
  const [commonPeriod, setCommonPeriod] = useState(true);
  const [data, setData] = useState<CompareResponse | null>(null);
  const [loading, setLoading] = useState(false);
  const [error, setError] = useState<string | null>(null);
  const [filter, setFilter] = useState("");
  const [tickerFilter, setTickerFilter] = useState<TickerFilter>("all");
  const [sidebarView, setSidebarView] = useState<"market" | "strategy">("market");
  const [expandedTicker, setExpandedTicker] = useState<string | null>(null);
  const [activeMetricHelp, setActiveMetricHelp] = useState<MetricHelpKey | null>(null);
  const [strategyCore, setStrategyCore] = useState("QQQ");
  const [strategyDefensive, setStrategyDefensive] = useState("BIL");
  const [strategyBuy, setStrategyBuy] = useState("QLD");
  const [coreWeight, setCoreWeight] = useState(70);
  const [drawdownTrigger, setDrawdownTrigger] = useState(5);
  const [trancheStep, setTrancheStep] = useState(5);
  const [trancheSize, setTrancheSize] = useState(5);
  const [maxBuyWeight, setMaxBuyWeight] = useState(30);
  const [sellRebound, setSellRebound] = useState(10);
  const [fundingRule, setFundingRule] = useState("reserve_only");
  const [reentryRule, setReentryRule] = useState("new_high");
  const [initialCapital, setInitialCapital] = useState(10000);
  const [strategyRun, setStrategyRun] = useState<BacktestRun | null>(null);
  const [selectedStrategyRuns, setSelectedStrategyRuns] = useState<BacktestRun[]>([]);
  const [selectedStrategyIds, setSelectedStrategyIds] = useState<number[]>([]);
  const [savedStrategies, setSavedStrategies] = useState<StrategyItem[]>([]);
  const [strategyLoading, setStrategyLoading] = useState(false);
  const [strategyError, setStrategyError] = useState<string | null>(null);
  const [previewRun, setPreviewRun] = useState<BacktestRun | null>(null);
  const [previewLoading, setPreviewLoading] = useState(false);
  const [previewError, setPreviewError] = useState<string | null>(null);
  const previewSeq = useRef(0);

  const startDate = useMemo(() => {
    if (customStart) return customStart;
    const active = PERIODS.find((item) => item.label === period);
    return active?.years ? dateYearsAgo(active.years) : "";
  }, [customStart, period]);
  const periodLabel = customStart || customEnd ? "Custom" : period;
  const previewVisible = sidebarView === "strategy" && previewRun !== null;
  const chartStrategyRuns = useMemo(
    () => (previewVisible && previewRun ? [...selectedStrategyRuns, previewRun] : selectedStrategyRuns),
    [previewRun, previewVisible, selectedStrategyRuns]
  );

  const filteredInstruments = useMemo(() => {
    const query = filter.trim().toLowerCase();
    return instruments.filter((item) => {
      const matchesQuery =
        !query ||
        item.ticker.toLowerCase().includes(query) ||
        item.name?.toLowerCase().includes(query) ||
        item.category?.toLowerCase().includes(query);
      return matchesQuery && matchesTickerFilter(item, tickerFilter);
    });
  }, [filter, instruments, tickerFilter]);

  const chartModel = useMemo(() => {
    const rows = new Map<string, ChartRow>();
    for (const point of data?.series || []) {
      rows.set(String(point.date), { ...point, date: String(point.date) });
    }
    for (const run of chartStrategyRuns) {
      const filteredSeries =
        run.series?.filter((point) => {
          if (startDate && point.date < startDate) return false;
          if (customEnd && point.date > customEnd) return false;
          return true;
        }) || [];
      const firstValue = filteredSeries.find((point) => Number.isFinite(point.strategy))?.strategy;
      if (!firstValue) continue;

      const strategyValues = new Map<string, number>();
      for (const point of filteredSeries) {
        const existing = rows.get(point.date) || { date: point.date };
        const normalizedValue = (point.strategy / firstValue) * 100;
        existing[`strategy_${run.id}`] = normalizedValue;
        rows.set(point.date, existing);
        strategyValues.set(point.date, normalizedValue);
      }

      for (const trade of run.trades || []) {
        if (startDate && trade.date < startDate) continue;
        if (customEnd && trade.date > customEnd) continue;
        const value = strategyValues.get(trade.date);
        if (value === undefined) continue;

        const marker = { ...trade, runId: run.id, runName: run.name, value };
        const existing = rows.get(trade.date) || { date: trade.date };
        existing.__tradeMarkers = [...(existing.__tradeMarkers || []), marker];
        if (trade.side === "BUY") existing[`__buyMarker_${run.id}`] = value + TRADE_MARKER_OFFSET;
        if (trade.side === "SELL") existing[`__sellMarker_${run.id}`] = value - TRADE_MARKER_OFFSET;
        rows.set(trade.date, existing);
      }
    }
    return {
      data: Array.from(rows.values()).sort((a, b) => String(a.date).localeCompare(String(b.date)))
    };
  }, [chartStrategyRuns, customEnd, data?.series, startDate]);

  const chartData = chartModel.data;

  async function loadInstruments() {
    try {
      const res = await fetch(`/api/instruments?source=${source}`);
      if (!res.ok) throw new Error("API not ready");
      const payload = (await res.json()) as Instrument[];
      if (payload.length > 0) setInstruments(payload);
    } catch {
      setInstruments(FALLBACK_INSTRUMENTS);
    }
  }

  async function loadComparison() {
    if (selected.length === 0) {
      setData(null);
      return;
    }

    setLoading(true);
    setError(null);
    const params = new URLSearchParams({
      tickers: selected.join(","),
      source,
      normalize: "100",
      common_period: String(commonPeriod)
    });
    if (startDate) params.set("start", startDate);
    if (customEnd) params.set("end", customEnd);

    try {
      const res = await fetch(`/api/compare?${params.toString()}`);
      if (!res.ok) {
        const detail = await res.text();
        throw new Error(detail || "Comparison request failed");
      }
      setData((await res.json()) as CompareResponse);
    } catch (err) {
      setError(err instanceof Error ? err.message : "Could not load comparison data.");
      setData(null);
    } finally {
      setLoading(false);
    }
  }

  useEffect(() => {
    loadInstruments();
    loadStrategies();
  }, []);

  useEffect(() => {
    loadComparison();
  }, [selected.join(","), startDate, customEnd, commonPeriod]);

  useEffect(() => {
    if (selectedStrategyIds.length === 0) {
      setSelectedStrategyRuns([]);
      return;
    }
    refreshSelectedStrategyRuns();
  }, [selectedStrategyIds.join(","), periodLabel, startDate, customEnd, savedStrategies.length]);

  useEffect(() => {
    if (sidebarView !== "strategy") {
      setPreviewLoading(false);
      return;
    }

    const requestId = previewSeq.current + 1;
    previewSeq.current = requestId;
    setPreviewError(null);

    const timer = window.setTimeout(async () => {
      setPreviewLoading(true);
      try {
        const res = await fetch("/api/strategies/preview", {
          method: "POST",
          headers: { "Content-Type": "application/json" },
          body: JSON.stringify(currentStrategyRequest(false))
        });
        if (!res.ok) throw new Error(await res.text());
        const payload = (await res.json()) as BacktestRun;
        if (previewSeq.current === requestId) setPreviewRun(payload);
      } catch (err) {
        if (previewSeq.current === requestId) {
          setPreviewRun(null);
          setPreviewError(err instanceof Error ? err.message : "Could not preview strategy.");
        }
      } finally {
        if (previewSeq.current === requestId) setPreviewLoading(false);
      }
    }, 500);

    return () => window.clearTimeout(timer);
  }, [
    sidebarView,
    source,
    customStart,
    customEnd,
    periodLabel,
    strategyCore,
    strategyDefensive,
    strategyBuy,
    coreWeight,
    drawdownTrigger,
    trancheStep,
    trancheSize,
    maxBuyWeight,
    sellRebound,
    fundingRule,
    reentryRule,
    initialCapital
  ]);

  function toggleTicker(ticker: string) {
    setSelected((prev) => {
      if (prev.includes(ticker)) return prev.filter((item) => item !== ticker);
      return [...prev, ticker].slice(0, 8);
    });
  }

  function leverageLabel(item: Instrument): string | undefined {
    return ETF_DETAILS[item.ticker]?.leverage || (/3x/i.test(item.category || "") ? "3x" : /2x/i.test(item.category || "") ? "2x" : undefined);
  }

  async function loadStrategies() {
    try {
      const res = await fetch("/api/strategies?limit=20");
      if (!res.ok) return;
      setSavedStrategies((await res.json()) as StrategyItem[]);
    } catch {
      setSavedStrategies([]);
    }
  }

  function currentStrategyName() {
    const defensiveWeight = Math.max(0, 100 - coreWeight);
    return `${strategyCore} ${coreWeight}/${defensiveWeight} + ${strategyBuy} dip`;
  }

  function currentStrategySpec() {
    const defensiveWeight = Math.max(0, 100 - coreWeight);
    return {
      base_portfolio: [
        { ticker: strategyCore, target_weight: coreWeight / 100 },
        { ticker: strategyDefensive, target_weight: defensiveWeight / 100 }
      ],
      signal_ticker: strategyCore,
      buy_ticker: strategyBuy,
      defensive_ticker: strategyDefensive,
      drawdown_trigger_pct: drawdownTrigger / 100,
      tranche_step_pct: trancheStep / 100,
      tranche_pct: trancheSize / 100,
      max_buy_weight: maxBuyWeight / 100,
      sell_rebound_pct: sellRebound / 100,
      sell_on_recover_peak: true,
      rebalance_on_exit: true,
      funding_rule: fundingRule,
      reentry_rule: reentryRule
    };
  }

  function currentStrategyRequest(buildDefaultPeriods: boolean) {
    return {
      name: currentStrategyName(),
      source,
      start: customStart || null,
      end: customEnd || null,
      period_label: periodLabel,
      build_default_periods: buildDefaultPeriods,
      initial_capital: initialCapital,
      spec: currentStrategySpec()
    };
  }

  function periodRunRequestBody(strategy?: StrategyItem) {
    return {
      name: strategy?.name || "Strategy",
      source,
      start: customStart || null,
      end: customEnd || null,
      period_label: periodLabel,
      initial_capital: strategy?.latest_run?.initial_capital || initialCapital,
      spec: strategy?.spec || {}
    };
  }

  async function ensureStrategyRun(strategyId: number) {
    const strategy = savedStrategies.find((item) => item.id === strategyId);
    const res = await fetch(`/api/strategies/${strategyId}/run`, {
      method: "POST",
      headers: { "Content-Type": "application/json" },
      body: JSON.stringify(periodRunRequestBody(strategy))
    });
    if (!res.ok) throw new Error(await res.text());
    return (await res.json()) as BacktestRun;
  }

  async function refreshSelectedStrategyRuns(ids = selectedStrategyIds) {
    if (ids.length === 0) {
      setSelectedStrategyRuns([]);
      return;
    }
    setStrategyLoading(true);
    setStrategyError(null);
    try {
      const runs = await Promise.all(ids.map((id) => ensureStrategyRun(id)));
      setSelectedStrategyRuns(runs);
      setStrategyRun(runs[runs.length - 1] || null);
      await loadStrategies();
    } catch (err) {
      setStrategyError(err instanceof Error ? err.message : "Could not load strategy period.");
    } finally {
      setStrategyLoading(false);
    }
  }

  async function toggleStrategy(strategyId: number) {
    if (selectedStrategyIds.includes(strategyId)) {
      setSelectedStrategyIds((prev) => prev.filter((id) => id !== strategyId));
      setSelectedStrategyRuns((prev) => prev.filter((run) => run.strategy_version_id !== strategyId));
      return;
    }
    const nextIds = [...selectedStrategyIds, strategyId];
    setSelectedStrategyIds(nextIds);
    await refreshSelectedStrategyRuns(nextIds);
  }

  async function deleteStrategy(strategyId: number) {
    setStrategyLoading(true);
    setStrategyError(null);
    try {
      const res = await fetch(`/api/strategies/${strategyId}`, { method: "DELETE" });
      if (!res.ok) throw new Error(await res.text());
      setSelectedStrategyIds((prev) => prev.filter((id) => id !== strategyId));
      setSelectedStrategyRuns((prev) => prev.filter((run) => run.strategy_version_id !== strategyId));
      setSavedStrategies((prev) => prev.filter((item) => item.id !== strategyId));
      setStrategyRun((prev) => (prev?.strategy_version_id === strategyId ? null : prev));
    } catch (err) {
      setStrategyError(err instanceof Error ? err.message : "Could not delete strategy.");
    } finally {
      setStrategyLoading(false);
    }
  }

  async function runStrategy() {
    setStrategyLoading(true);
    setStrategyError(null);
    const body = currentStrategyRequest(true);

    try {
      const res = await fetch("/api/strategies/run-bundle", {
        method: "POST",
        headers: { "Content-Type": "application/json" },
        body: JSON.stringify(body)
      });
      if (!res.ok) throw new Error(await res.text());
      const payload = (await res.json()) as StrategyBundleResponse;
      setStrategyRun(payload.selected_run);
      setSelectedStrategyIds((prev) => (prev.includes(payload.strategy.id) ? prev : [...prev, payload.strategy.id]));
      setSelectedStrategyRuns((prev) => {
        const rest = prev.filter((run) => run.strategy_version_id !== payload.strategy.id);
        return [...rest, payload.selected_run];
      });
      previewSeq.current += 1;
      setPreviewRun(null);
      setPreviewLoading(false);
      await loadStrategies();
    } catch (err) {
      setStrategyError(err instanceof Error ? err.message : "Could not run strategy.");
    } finally {
      setStrategyLoading(false);
    }
  }

  return (
    <main className="app-shell">
      <header className="topbar">
        <div>
          <div className="eyebrow">Local MySQL data source</div>
          <h1>ETF Compare Lab</h1>
        </div>
        <button className="icon-button" onClick={loadComparison} title="Refresh comparison">
          <RefreshCw size={18} />
        </button>
      </header>

      <section className="layout">
        <aside className="sidebar">
          <div className="panel-title">
            <SlidersHorizontal size={17} />
            <span>Controls</span>
          </div>

          <div className="sidebar-switch" aria-label="Sidebar view">
            <button
              className={sidebarView === "market" ? "active" : ""}
              type="button"
              onClick={() => setSidebarView("market")}
            >
              Market
            </button>
            <button
              className={sidebarView === "strategy" ? "active" : ""}
              type="button"
              onClick={() => setSidebarView("strategy")}
            >
              Strategy
            </button>
          </div>

          {sidebarView === "market" && (
            <>
          <label className="field-label" htmlFor="search">
            ETF
          </label>
          <div className="search-box">
            <Search size={16} />
            <input
              id="search"
              value={filter}
              onChange={(event) => setFilter(event.target.value)}
              placeholder="Search ticker"
            />
          </div>

          <div className="ticker-filter-grid" aria-label="Ticker filters">
            {TICKER_FILTERS.map((item) => (
              <button
                key={item.value}
                className={tickerFilter === item.value ? "active" : ""}
                type="button"
                onClick={() => setTickerFilter(item.value)}
              >
                {item.label}
              </button>
            ))}
          </div>

          <div className="ticker-list">
            {filteredInstruments.map((item) => {
              const detail = ETF_DETAILS[item.ticker];
              const badge = leverageLabel(item);
              const expanded = expandedTicker === item.ticker;

              return (
                <div className={`ticker-item ${expanded ? "expanded" : ""}`} key={item.ticker}>
                  <div className="ticker-row">
                    <input
                      type="checkbox"
                      checked={selected.includes(item.ticker)}
                      onChange={() => toggleTicker(item.ticker)}
                      aria-label={`Select ${item.ticker}`}
                    />
                    <button
                      className="ticker-summary-button"
                      type="button"
                      aria-expanded={expanded}
                      onClick={() => setExpandedTicker(expanded ? null : item.ticker)}
                    >
                      <span className="ticker-code">
                        {item.ticker}
                        {badge && <span className="leverage-badge">{badge}</span>}
                      </span>
                      <span className="ticker-name">{item.category || item.name || "ETF"}</span>
                      <ChevronDown size={14} className="chevron" />
                    </button>
                  </div>

                  {expanded && (
                    <div className="ticker-details">
                      <div className="ticker-full-name">{item.name || item.ticker}</div>
                      <p>{detail?.description || "ETF price history loaded from the selected market data source."}</p>
                      <div className="detail-meta">
                        <span>{detail?.exposure || item.category || "ETF"}</span>
                        {item.first_date && item.last_date && <span>{`${item.first_date} - ${item.last_date}`}</span>}
                      </div>
                    </div>
                  )}
                </div>
              );
            })}
          </div>

          <div className="strategy-run-panel">
            <div className="field-label strategy-run-label">Strategies</div>
            <div className="strategy-run-list">
              {savedStrategies.length === 0 ? (
                <div className="strategy-run-empty">Run a strategy to create a virtual ticker.</div>
              ) : (
                savedStrategies.map((strategy) => {
                  const checked = selectedStrategyIds.includes(strategy.id);
                  const currentRun = selectedStrategyRuns.find((run) => run.strategy_version_id === strategy.id);
                  const displayRun = currentRun || strategy.latest_run;
                  return (
                    <div className={`strategy-run-item ${checked ? "selected" : ""}`} key={strategy.id}>
                      <input
                        type="checkbox"
                        checked={checked}
                        onChange={() => toggleStrategy(strategy.id)}
                        aria-label={`Select strategy ${strategy.name}`}
                      />
                      <button className="strategy-run-summary" type="button" onClick={() => toggleStrategy(strategy.id)}>
                        <span className="virtual-ticker">{`STR ${strategy.id}`}</span>
                        <span className="strategy-run-name">{strategy.name}</span>
                        <strong>{displayRun ? formatMultiple(displayRun.metrics?.final_multiple) : "-"}</strong>
                      </button>
                      <button
                        className="delete-run-button"
                        type="button"
                        onClick={() => deleteStrategy(strategy.id)}
                        title={`Delete ${strategy.name}`}
                        aria-label={`Delete ${strategy.name}`}
                      >
                        <Trash2 size={13} />
                      </button>
                    </div>
                  );
                })
              )}
            </div>
          </div>

          <label className="field-label">Period</label>
          <div className="segmented">
            {PERIODS.map((item) => (
              <button
                key={item.label}
                className={period === item.label && !customStart ? "active" : ""}
                onClick={() => {
                  setCustomStart("");
                  setPeriod(item.label);
                }}
              >
                {item.label}
              </button>
            ))}
          </div>

          <div className="date-grid">
            <label>
              <span>Start</span>
              <input type="date" value={customStart} onChange={(event) => setCustomStart(event.target.value)} />
            </label>
            <label>
              <span>End</span>
              <input type="date" value={customEnd} onChange={(event) => setCustomEnd(event.target.value)} />
            </label>
          </div>

          <label className="toggle-row">
            <input
              type="checkbox"
              checked={commonPeriod}
              onChange={(event) => setCommonPeriod(event.target.checked)}
            />
            <span>Use common trading dates</span>
          </label>
            </>
          )}

          {sidebarView === "strategy" && (
          <div className="strategy-builder">
            <div className="panel-title small">
              <span>Strategy</span>
            </div>

            <div className="strategy-section">
              <div className="strategy-section-title">Base Portfolio</div>
              <div className="strategy-grid two">
                <label>
                  <span>Core</span>
                  <select value={strategyCore} onChange={(event) => setStrategyCore(event.target.value)}>
                    {instruments.map((item) => (
                      <option key={item.ticker} value={item.ticker}>
                        {item.ticker}
                      </option>
                    ))}
                  </select>
                </label>
                <label>
                  <span>Reserve</span>
                  <select value={strategyDefensive} onChange={(event) => setStrategyDefensive(event.target.value)}>
                    {instruments.map((item) => (
                      <option key={item.ticker} value={item.ticker}>
                        {item.ticker}
                      </option>
                    ))}
                  </select>
                </label>
                <label>
                  <span>Core %</span>
                  <input type="number" min="0" max="100" value={coreWeight} onChange={(event) => setCoreWeight(Number(event.target.value))} />
                </label>
                <label>
                  <span>Capital</span>
                  <input
                    type="number"
                    min="1000"
                    step="1000"
                    value={initialCapital}
                    onChange={(event) => setInitialCapital(Number(event.target.value))}
                  />
                </label>
              </div>
            </div>

            <div className="strategy-section">
              <div className="strategy-section-title">Dip Buying</div>
              <div className="strategy-grid three">
                <label>
                  <span>Buy</span>
                  <select value={strategyBuy} onChange={(event) => setStrategyBuy(event.target.value)}>
                    {instruments.map((item) => (
                      <option key={item.ticker} value={item.ticker}>
                        {item.ticker}
                      </option>
                    ))}
                  </select>
                </label>
                <label>
                  <span>Start -%</span>
                  <input type="number" min="1" max="80" value={drawdownTrigger} onChange={(event) => setDrawdownTrigger(Number(event.target.value))} />
                </label>
                <label>
                  <span>Every -%</span>
                  <input type="number" min="1" max="80" value={trancheStep} onChange={(event) => setTrancheStep(Number(event.target.value))} />
                </label>
                <label>
                  <span>Buy %</span>
                  <input type="number" min="1" max="100" value={trancheSize} onChange={(event) => setTrancheSize(Number(event.target.value))} />
                </label>
                <label>
                  <span>Max %</span>
                  <input type="number" min="1" max="100" value={maxBuyWeight} onChange={(event) => setMaxBuyWeight(Number(event.target.value))} />
                </label>
                <label>
                  <span>Funding</span>
                  <select value={fundingRule} onChange={(event) => setFundingRule(event.target.value)}>
                    <option value="reserve_only">Reserve only</option>
                    <option value="reserve_then_core">Reserve then core</option>
                  </select>
                </label>
              </div>
            </div>

            <div className="strategy-section">
              <div className="strategy-section-title">Exit</div>
              <div className="strategy-grid two">
                <label>
                  <span>Rebound %</span>
                  <input type="number" min="1" max="100" value={sellRebound} onChange={(event) => setSellRebound(Number(event.target.value))} />
                </label>
                <label>
                  <span>Re-entry</span>
                  <select value={reentryRule} onChange={(event) => setReentryRule(event.target.value)}>
                    <option value="new_high">After new high</option>
                    <option value="immediate">Immediate</option>
                  </select>
                </label>
              </div>
              <div className="strategy-note">Exit sells the leveraged sleeve, rebalances to base, then waits by the re-entry rule.</div>
            </div>

            <button className="run-strategy-button" type="button" onClick={runStrategy} disabled={strategyLoading}>
              {strategyLoading ? "Running" : "Run strategy"}
            </button>

            {previewError && <div className="strategy-error">{previewError}</div>}
            {strategyError && <div className="strategy-error">{strategyError}</div>}

            {previewRun && (
              <div className="strategy-result preview-result">
                <div>
                  <strong>Live preview</strong>
                  <span>{`${previewRun.period_label || "Custom"} · ${previewRun.start} - ${previewRun.end}`}</span>
                </div>
                <div className="strategy-result-grid">
                  <span>CAGR {formatPercent(previewRun.metrics.cagr)}</span>
                  <span>MDD {formatPercent(previewRun.metrics.mdd)}</span>
                  <span>{formatMultiple(previewRun.metrics.final_multiple)}</span>
                  <span>{previewRun.metrics.trade_count || 0} trades</span>
                </div>
              </div>
            )}

            {strategyRun && (
              <div className="strategy-result">
                <div>
                  <strong>{strategyRun.name}</strong>
                  <span>{`${strategyRun.period_label || "Custom"} · ${strategyRun.start} - ${strategyRun.end}`}</span>
                </div>
                <div className="strategy-result-grid">
                  <span>CAGR {formatPercent(strategyRun.metrics.cagr)}</span>
                  <span>MDD {formatPercent(strategyRun.metrics.mdd)}</span>
                  <span>{formatMultiple(strategyRun.metrics.final_multiple)}</span>
                  <span>{strategyRun.metrics.trade_count || 0} trades</span>
                </div>
              </div>
            )}

          </div>
          )}
        </aside>

        <section className="workspace">
          <div className="chart-panel">
            <div className="section-header">
              <div>
                <h2>Normalized Growth</h2>
                <p>
                  {data?.start && data?.end ? `${data.start} to ${data.end}` : "Select ETFs and load data"}
                </p>
              </div>
              <div className="status-pill">
                {loading
                  ? "Loading"
                  : previewLoading
                    ? "Previewing..."
                    : `${selected.length} ETF${selectedStrategyRuns.length ? ` + ${selectedStrategyRuns.length} strat` : ""}${previewVisible ? " + preview" : ""}`}
              </div>
            </div>

            {error ? (
              <div className="empty-state">
                <strong>API data is not available yet.</strong>
                <span>Start the backend and import prices into MySQL, then refresh.</span>
              </div>
            ) : (
              <div className="chart-frame">
                <ResponsiveContainer width="100%" height={430}>
                  <ComposedChart
                    data={chartData}
                    margin={{ top: 16, right: 24, bottom: 4, left: 8 }}
                    accessibilityLayer={false}
                  >
                    <CartesianGrid stroke="#e5e7eb" vertical={false} />
                    <XAxis
                      dataKey="date"
                      tickFormatter={(value) => compactDate(String(value))}
                      minTickGap={42}
                      stroke="#6b7280"
                    />
                    <YAxis stroke="#6b7280" tickFormatter={(value) => `${Number(value).toFixed(0)}`} />
                    <Tooltip content={<ChartTooltip />} />
                    <Legend />
                    {selected.map((ticker, index) => (
                      <Line
                        key={ticker}
                        type="monotone"
                        dataKey={ticker}
                        stroke={COLORS[index % COLORS.length]}
                        strokeWidth={2}
                        dot={false}
                        activeDot={{ r: 4 }}
                        connectNulls={false}
                      />
                    ))}
                    {chartStrategyRuns.map((run, index) => (
                      <Line
                        key={`strategy-${run.id}`}
                        type="monotone"
                        dataKey={`strategy_${run.id}`}
                        name={`${run.is_preview ? "Preview" : run.name}${run.period_label ? ` · ${run.period_label}` : ""}`}
                        stroke={run.is_preview ? "#0f766e" : index % 2 === 0 ? "#111827" : "#475569"}
                        strokeWidth={run.is_preview ? 2.5 : 3}
                        strokeDasharray={run.is_preview ? "2 5" : "6 4"}
                        dot={false}
                        activeDot={{ r: 4 }}
                        connectNulls={false}
                      />
                    ))}
                    {chartStrategyRuns.flatMap((run) => {
                      const buyKey = `__buyMarker_${run.id}`;
                      const sellKey = `__sellMarker_${run.id}`;
                      const layers = [];
                      if (chartData.some((point) => typeof point[buyKey] === "number")) {
                        layers.push(
                          <Line
                            key={`buy-marker-${run.id}`}
                            type="monotone"
                            dataKey={buyKey}
                            name="Buy trades"
                            legendType="triangle"
                            stroke="#059669"
                            strokeOpacity={0}
                            dot={(props: { cx?: number; cy?: number }) => <TradeMarkerDot {...props} side="BUY" />}
                            activeDot={false}
                            connectNulls={false}
                            isAnimationActive={false}
                          />
                        );
                      }
                      if (chartData.some((point) => typeof point[sellKey] === "number")) {
                        layers.push(
                          <Line
                            key={`sell-marker-${run.id}`}
                            type="monotone"
                            dataKey={sellKey}
                            name="Sell trades"
                            legendType="triangle"
                            stroke="#dc2626"
                            strokeOpacity={0}
                            dot={(props: { cx?: number; cy?: number }) => <TradeMarkerDot {...props} side="SELL" />}
                            activeDot={false}
                            connectNulls={false}
                            isAnimationActive={false}
                          />
                        );
                      }
                      return layers;
                    })}
                  </ComposedChart>
                </ResponsiveContainer>
              </div>
            )}
          </div>

          <div className="table-panel">
            <div className="section-header compact">
              <div>
                <h2>Metrics</h2>
                <p>Adjusted close, start = 100</p>
              </div>
            </div>
            <div className="metrics-table-wrap">
              {activeMetricHelp && (
                <div className="metric-help-panel">
                  <div>
                    <strong>{METRIC_HELP[activeMetricHelp].title}</strong>
                    <p>{METRIC_HELP[activeMetricHelp].body}</p>
                    <span>{METRIC_HELP[activeMetricHelp].read}</span>
                  </div>
                </div>
              )}
              <table className="metrics-table">
                <thead>
                  <tr>
                    {METRIC_COLUMNS.map((key) => (
                      <th key={key}>
                        <button
                          className={`metric-help-trigger ${activeMetricHelp === key ? "active" : ""}`}
                          type="button"
                          aria-expanded={activeMetricHelp === key}
                          onClick={() => setActiveMetricHelp(activeMetricHelp === key ? null : key)}
                        >
                          {METRIC_HELP[key].label}
                        </button>
                      </th>
                    ))}
                  </tr>
                </thead>
                <tbody>
	                  {selected.map((ticker) => {
	                    const metric = data?.metrics[ticker];
	                    return (
	                      <tr key={ticker}>
                        <td>
                          <span className="metric-ticker">{ticker}</span>
                        </td>
                        <td>{formatPercent(metric?.cagr)}</td>
                        <td>{formatPercent(metric?.avg_return)}</td>
                        <td>{formatPercent(metric?.vol_drag)}</td>
                        <td className="negative">{formatPercent(metric?.mdd)}</td>
                        <td>{formatPercent(metric?.volatility)}</td>
                        <td>{formatPercent(metric?.total_return)}</td>
                        <td>{formatMultiple(metric?.final_multiple)}</td>
	                      </tr>
	                    );
	                  })}
	                  {chartStrategyRuns.map((run) => {
	                    const metric = run.metrics;
	                    return (
	                      <tr className="strategy-metric-row" key={`metric-strategy-${run.id}`}>
	                        <td>
	                          <div className="metric-strategy-label">
	                            <span className="metric-ticker">{run.is_preview ? "Preview" : `STR ${run.strategy_version_id || run.id}`}</span>
	                            <span className="metric-period-badge">{run.period_label || "Custom"}</span>
	                            <small>{run.name}</small>
	                          </div>
	                        </td>
	                        <td>{formatPercent(metric?.cagr)}</td>
	                        <td>{formatPercent(metric?.avg_return)}</td>
	                        <td>{formatPercent(metric?.vol_drag)}</td>
	                        <td className="negative">{formatPercent(metric?.mdd)}</td>
	                        <td>{formatPercent(metric?.volatility)}</td>
	                        <td>{formatPercent(metric?.total_return)}</td>
	                        <td>{formatMultiple(metric?.final_multiple)}</td>
	                      </tr>
	                    );
	                  })}
	                </tbody>
	              </table>
            </div>
          </div>
        </section>
      </section>
    </main>
  );
}
