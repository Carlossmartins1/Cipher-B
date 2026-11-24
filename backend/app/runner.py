"""Traduce las peticiones de la API a llamadas a los servicios (sin dependencias de FastAPI)."""

from __future__ import annotations

from datetime import date

import numpy as np
import pandas as pd

from app.schemas import BacktestRequest, OptimizeRequest
from core.config import TIMEFRAMES
from indicators.cipher_b import SIGNAL_COLUMNS, CipherBParams
from services.backtester import (
    BacktestConfig,
    CostConfig,
    ExitConfig,
    PreparedData,
    RiskConfig,
    prepare,
    run_backtest,
)
from services.data_loader import Coverage, get_loader
from services.montecarlo import MonteCarloConfig, run_montecarlo
from services.optimizer import GridSpec, OptimizeSettings, run_grid
from services.strategy import FilterConfig, StrategyConfig
from services.ticker_normalizer import ResolvedSymbol, resolve

IN_SAMPLE_PCT = 70.0  # CLAUDE.md: siempre 70% IS / 30% OOS
WARMUP_BARS = 400  # velas extra antes de `start` para calentar WaveTrend / EMA200 / ATR
MAX_EQUITY_POINTS = 2000


def build_config(req: BacktestRequest, rs: ResolvedSymbol) -> BacktestConfig:
    s = req.strategy
    costs = req.costs.model_dump() if req.costs else dict(rs.cost_defaults)
    return BacktestConfig(
        strategy=StrategyConfig(
            direction=s.direction, long_triggers=list(s.long_triggers), short_triggers=list(s.short_triggers),
            trigger_mode=s.trigger_mode, confluence_window=s.confluence_window,
            filters=FilterConfig(**s.filters.model_dump()),
        ),
        exits=ExitConfig(**req.exits.model_dump()),
        costs=CostConfig(**costs),
        risk=RiskConfig(**req.risk.model_dump()),
        in_sample_pct=IN_SAMPLE_PCT,
    )


def _ts(d: date | None) -> pd.Timestamp | None:
    return pd.Timestamp(d, tz="UTC") if d else None


def load_prepared(rs: ResolvedSymbol, tf: str, start: date | None, end: date | None,
                  mfi_zero_range: str = "nan") -> tuple[PreparedData, Coverage]:
    start_ts = _ts(start)
    load_from = start_ts - pd.Timedelta(seconds=TIMEFRAMES[tf] * WARMUP_BARS) if start_ts is not None else None
    end_ts = _ts(end) + pd.Timedelta(days=1) - pd.Timedelta(seconds=1) if end else None
    df, cov = get_loader().load(rs, tf, load_from, end_ts)
    data = prepare(df, trade_from=start_ts, params=CipherBParams(mfi_zero_range=mfi_zero_range),
                   tf_seconds=TIMEFRAMES[tf])
    if len(df) - data.trade_start < 50:
        raise ValueError(f"Muy pocas velas operables ({len(df) - data.trade_start}) para {rs.provider_symbol} {tf}")
    # La cobertura que ve el usuario es la del periodo operable
    cov.first = df.index[data.trade_start].isoformat()
    cov.bars = len(df) - data.trade_start
    return data, cov


def _downsample(n: int, keep: list[int]) -> np.ndarray:
    if n <= MAX_EQUITY_POINTS:
        return np.arange(n)
    idx = np.linspace(0, n - 1, MAX_EQUITY_POINTS).round().astype(int)
    return np.unique(np.concatenate([idx, keep]))


def equity_payload(eq: pd.Series) -> dict:
    values = eq.to_numpy(dtype=float)
    dd = values / np.maximum.accumulate(values) - 1.0
    idx = _downsample(len(values), [int(np.argmin(dd))])
    return {
        "time": [t.isoformat() for t in eq.index[idx]],
        "equity": values[idx].round(2).tolist(),
        "drawdown_pct": (dd[idx] * 100).round(3).tolist(),
    }


def run_backtest_request(req: BacktestRequest) -> dict:
    rs = resolve(req.ticker)
    data, cov = load_prepared(rs, req.timeframe, req.start, req.end, req.mfi_zero_range)
    cfg = build_config(req, rs)
    res = run_backtest(data, cfg)

    mc_req = req.montecarlo
    mc: dict = {"available": False, "reason": "Montecarlo desactivado", "n_trades": 0}
    if mc_req.enabled:
        src = res["full"]["trades"] if mc_req.source == "full" else res["out_of_sample"]["trades"]
        mc = run_montecarlo(
            [t["ret_on_equity"] for t in src], cfg.risk.initial_capital,
            MonteCarloConfig(n_sims=mc_req.n_sims, method=mc_req.method, ruin_threshold_pct=mc_req.ruin_threshold_pct,
                             skip_prob=mc_req.skip_prob, seed=mc_req.seed),
        )
        mc["source"] = mc_req.source

    return {
        "resolved": rs.to_dict(),
        "coverage": cov.to_dict(),
        "costs_used": {k: getattr(cfg.costs, k) for k in ("commission_pct", "slippage_pct",
                                                           "swap_long_daily_pct", "swap_short_daily_pct")},
        "split_time": res["split_time"],
        "metrics": {k: res[k]["metrics"] for k in ("full", "in_sample", "out_of_sample")},
        "trades": res["full"]["trades"],
        "equity_curve": equity_payload(res["full"]["equity"]),
        "montecarlo": mc,
    }


def signals_request(ticker: str, tf: str, start: date | None, end: date | None, limit: int) -> dict:
    rs = resolve(ticker)
    data, cov = load_prepared(rs, tf, start, end)
    cb, df = data.cb.iloc[data.trade_start:], data.df.iloc[data.trade_start:]
    events = []
    for col in SIGNAL_COLUMNS:
        for t in cb.index[cb[col].to_numpy(dtype=bool)]:
            pivot = cb.at[t, "pivot_time"] if col not in ("buySignal", "sellSignal") else None
            events.append({
                "time": t.isoformat(),
                "pivot_time": pivot.isoformat() if pivot is not None and not pd.isna(pivot) else None,
                "signal": col,
                "close": float(df.at[t, "close"]),
                "wt1": float(cb.at[t, "wt1"]),
                "wt2": float(cb.at[t, "wt2"]),
            })
    events.sort(key=lambda e: e["time"], reverse=True)
    return {"resolved": rs.to_dict(), "coverage": cov.to_dict(), "events": events[:limit]}


def optimize_request(req: OptimizeRequest, progress, cancelled) -> dict:
    rs = resolve(req.base.ticker)
    datasets, coverages = {}, {}
    for tf in req.grid.timeframes:
        datasets[tf], cov = load_prepared(rs, tf, req.base.start, req.base.end, req.base.mfi_zero_range)
        coverages[tf] = cov.to_dict()
    base = build_config(req.base, rs)
    spec = GridSpec(**req.grid.model_dump())
    settings = OptimizeSettings(objective=req.objective, min_trades=req.min_trades, wf_mode=req.wf_mode,
                                n_windows=req.n_windows, in_sample_pct=IN_SAMPLE_PCT)
    out = run_grid(datasets, base, spec, settings, progress=progress, cancelled=cancelled)
    out["coverage"] = coverages
    return out
