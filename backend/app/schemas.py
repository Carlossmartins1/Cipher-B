"""Esquemas Pydantic v2 de la API (fuente de los tipos TypeScript del frontend)."""

from __future__ import annotations

from datetime import date
from typing import Literal

from pydantic import BaseModel, Field

from core.config import MC_MAX_SIMS, MC_MIN_SIMS

Timeframe = Literal["1h", "2h", "3h", "4h", "1d"]
LongTrigger = Literal["buySignal", "wtGoldBuy", "wtBullDiv", "wtBullDiv_add", "buySignalDiv"]
ShortTrigger = Literal["sellSignal", "wtBearDiv", "wtBearDiv_add", "sellSignalDiv"]
ExitSignal = Literal["buySignal", "sellSignal", "wtBullDiv", "wtBearDiv", "wtBullDiv_add", "wtBearDiv_add",
                     "wtGoldBuy", "buySignalDiv", "sellSignalDiv"]
Number = float | int | bool | None


# ------------------------------------------------------------------ requests

class FiltersIn(BaseModel):
    rsi_min: float | None = Field(None, ge=0, le=100)
    rsi_max: float | None = Field(None, ge=0, le=100)
    stoch_k_min: float | None = Field(None, ge=0, le=100)
    stoch_k_max: float | None = Field(None, ge=0, le=100)
    mfi_min: float | None = None
    mfi_max: float | None = None
    mfi_rising_bars: int = Field(0, ge=0, le=50)
    trend_filter: bool = False
    trend_ema_len: int = Field(200, ge=2, le=1000)
    mirror_for_short: bool = True


class StrategyIn(BaseModel):
    direction: Literal["long", "short", "both"] = "long"
    long_triggers: list[LongTrigger] = ["buySignal"]
    short_triggers: list[ShortTrigger] = ["sellSignal"]
    trigger_mode: Literal["any", "all"] = "any"
    confluence_window: int = Field(0, ge=0, le=50)
    filters: FiltersIn = FiltersIn()


class ExitsIn(BaseModel):
    atr_len: int = Field(14, ge=2, le=200)
    atr_sl_mult: float = Field(1.5, gt=0, le=20)
    use_take_profit: bool = True
    rr_ratio: float = Field(2.0, gt=0, le=20)
    exit_on_opposite: bool = False
    exit_long_on: list[ExitSignal] = ["sellSignal"]
    exit_short_on: list[ExitSignal] = ["buySignal"]


class CostsIn(BaseModel):
    commission_pct: float = Field(0.04, ge=0, le=2)
    slippage_pct: float = Field(0.02, ge=0, le=2)
    swap_long_daily_pct: float = Field(0.03, ge=-1, le=2)
    swap_short_daily_pct: float = Field(0.03, ge=-1, le=2)


class RiskIn(BaseModel):
    initial_capital: float = Field(10_000, gt=0)
    risk_pct: float = Field(1.0, gt=0, le=100)
    max_leverage: float = Field(10, gt=0, le=200)


class MonteCarloIn(BaseModel):
    enabled: bool = True
    n_sims: int = Field(1000, ge=MC_MIN_SIMS, le=MC_MAX_SIMS)
    method: Literal["bootstrap", "permutation"] = "bootstrap"
    ruin_threshold_pct: float = Field(30, gt=0, lt=100)
    skip_prob: float = Field(0.0, ge=0, lt=1)
    seed: int | None = 42
    source: Literal["full", "out_of_sample"] = "full"


class BacktestRequest(BaseModel):
    ticker: str = Field(..., min_length=1, examples=["BINANCE:BTCUSDT", "OANDA:XAUUSD", "ICEUS:CC1!"])
    timeframe: Timeframe = "4h"
    start: date | None = None
    end: date | None = None
    strategy: StrategyIn = StrategyIn()
    exits: ExitsIn = ExitsIn()
    costs: CostsIn | None = Field(None, description="None = costes por defecto de la clase de activo")
    risk: RiskIn = RiskIn()
    montecarlo: MonteCarloIn = MonteCarloIn()
    mfi_zero_range: Literal["nan", "zero"] = "nan"


class GridIn(BaseModel):
    timeframes: list[Timeframe] = Field(["4h"], min_length=1)
    long_trigger_sets: list[list[LongTrigger]] = [["buySignal"]]
    short_trigger_sets: list[list[ShortTrigger]] = [["sellSignal"]]
    atr_sl_mult: list[float] = Field([1.5], min_length=1)
    rr_ratio: list[float] = Field([2.0], min_length=1)
    exit_on_opposite: list[bool] = Field([False], min_length=1)
    trend_filter: list[bool] = Field([False], min_length=1)
    rsi_max: list[float | None] = Field([None], min_length=1)
    mfi_rising_bars: list[int] = Field([0], min_length=1)


class OptimizeRequest(BaseModel):
    base: BacktestRequest
    grid: GridIn = GridIn()
    objective: Literal["profit_factor", "sharpe", "expectancy_r", "total_return"] = "profit_factor"
    min_trades: int = Field(10, ge=1)
    wf_mode: Literal["holdout", "rolling"] = "holdout"
    n_windows: int = Field(4, ge=2, le=12)


# ------------------------------------------------------------------ responses

class CostDefaults(BaseModel):
    commission_pct: float
    slippage_pct: float
    swap_long_daily_pct: float
    swap_short_daily_pct: float


class ResolvedOut(BaseModel):
    input: str
    provider: Literal["ccxt", "yfinance"]
    provider_symbol: str
    display_name: str
    asset_class: str
    market_type: str
    exchange_id: str | None
    fallback_exchange_id: str | None
    tv_exchange: str | None
    is_proxy: bool
    notes: list[str]
    cost_defaults: CostDefaults
    cache_key: str


class AssetOut(BaseModel):
    ticker: str
    label: str
    group: str
    resolved: ResolvedOut


class AssetsResponse(BaseModel):
    favorites: list[AssetOut]
    timeframes: list[Timeframe]
    long_triggers: list[str]
    short_triggers: list[str]


class CoverageOut(BaseModel):
    ticker: str
    provider_symbol: str
    source: str
    timeframe: str
    native_timeframe: str
    resampled: bool
    first: str | None
    last: str | None
    bars: int
    partial_buckets: int
    repaired_bars: int
    missing_bars: int | None
    warnings: list[str]


class TradeOut(BaseModel):
    segment: Literal["in_sample", "out_of_sample", "full"]
    direction: Literal["long", "short"]
    signal_time: str
    entry_time: str
    entry_price: float
    exit_time: str
    exit_price: float
    exit_reason: Literal["stop_loss", "take_profit", "signal", "end_of_data"]
    stop_loss: float
    take_profit: float | None
    size: float
    notional: float
    pnl: float
    gross_pnl: float
    fees: float
    funding: float
    slippage_cost: float
    r_multiple: float
    ret_on_equity: float
    equity_after: float
    bars_held: int
    days_held: float


class EquityCurveOut(BaseModel):
    time: list[str]
    equity: list[float]
    drawdown_pct: list[float]


class Percentiles(BaseModel):
    p5: float
    p25: float
    p50: float
    p75: float
    p95: float


class MonteCarloOut(BaseModel):
    available: bool
    reason: str | None = None
    method: str | None = None
    source: str | None = None
    n_sims: int | None = None
    n_trades: int = 0
    seed: int | None = None
    final_equity_invariant: bool = False
    x: list[int] = []
    real_curve: list[float] = []
    sample_curves: list[list[float]] = []
    bands: dict[str, list[float]] = {}
    final_equity: Percentiles | None = None
    total_return_pct: Percentiles | None = None
    max_drawdown_pct: Percentiles | None = None
    real_final_equity: float | None = None
    real_max_drawdown_pct: float | None = None
    ruin_threshold_pct: float | None = None
    probability_of_ruin_pct: float | None = None
    probability_of_loss_pct: float | None = None
    drawdown_histogram: dict[str, list[float]] | None = None


class BacktestResponse(BaseModel):
    resolved: ResolvedOut
    coverage: CoverageOut
    costs_used: CostDefaults
    split_time: str
    metrics: dict[str, dict[str, Number]]  # full / in_sample / out_of_sample
    trades: list[TradeOut]
    equity_curve: EquityCurveOut
    montecarlo: MonteCarloOut


class SignalEvent(BaseModel):
    time: str
    pivot_time: str | None
    signal: str
    close: float
    wt1: float | None
    wt2: float | None


class SignalsResponse(BaseModel):
    resolved: ResolvedOut
    coverage: CoverageOut
    events: list[SignalEvent]


class GridRowOut(BaseModel):
    id: str
    rank: int
    timeframe: str
    params: dict
    in_sample: dict[str, Number]
    out_of_sample: dict[str, Number]
    is_score: float | None
    oos_score: float | None
    degradation: float | None
    overfit: bool
    valid: bool
    is_window_scores: list[float | None]
    oos_window_metrics: list[dict[str, Number]]


class OptimizeResult(BaseModel):
    rows: list[GridRowOut]
    walk_forward: dict | None
    total_combinations: int
    evaluated: int
    objective: str
    wf_mode: str
    coverage: dict[str, CoverageOut]


class JobOut(BaseModel):
    job_id: str
    status: Literal["queued", "running", "done", "error", "cancelled"]
    progress: float
    done: int
    total: int
    message: str | None = None
    result: OptimizeResult | None = None
