"""Grid Search con validación In-Sample / Out-of-Sample y Walk-Forward.

- Se optimizan parámetros de ESTRATEGIA (triggers, filtros, salidas) y el timeframe; los
  parámetros del indicador quedan fijos a los del Pine.
- ``holdout``: un único corte 70% IS / 30% OOS.
- ``rolling``: el histórico operable se divide en ``n_windows`` ventanas consecutivas, cada una
  con su corte IS/OOS. Cada combinación se evalúa en todas; además, en cada ventana se elige la mejor
  combinación por IS y se mide en su OOS (eficiencia walk-forward).
- La selección siempre se hace con métricas IS; el OOS es validación ciega.
"""

from __future__ import annotations

import copy
import itertools
import math
import os
from collections.abc import Callable
from concurrent.futures import ProcessPoolExecutor, as_completed
from dataclasses import dataclass, field
from typing import Literal

import numpy as np
import pandas as pd

from core.config import MAX_GRID_COMBINATIONS
from services.backtester import BacktestConfig, PreparedData, simulate
from services.metrics import clean, compute_metrics

Objective = Literal["profit_factor", "sharpe", "expectancy_r", "total_return"]
SUMMARY_KEYS = ("trades", "win_rate", "profit_factor", "expectancy_r", "total_return", "max_drawdown", "sharpe")


@dataclass
class GridSpec:
    timeframes: list[str] = field(default_factory=lambda: ["4h"])
    long_trigger_sets: list[list[str]] = field(default_factory=lambda: [["buySignal"]])
    short_trigger_sets: list[list[str]] = field(default_factory=lambda: [["sellSignal"]])
    atr_sl_mult: list[float] = field(default_factory=lambda: [1.5])
    rr_ratio: list[float] = field(default_factory=lambda: [2.0])
    exit_on_opposite: list[bool] = field(default_factory=lambda: [False])
    trend_filter: list[bool] = field(default_factory=lambda: [False])
    rsi_max: list[float | None] = field(default_factory=lambda: [None])
    mfi_rising_bars: list[int] = field(default_factory=lambda: [0])


@dataclass
class OptimizeSettings:
    objective: Objective = "profit_factor"
    min_trades: int = 10
    wf_mode: Literal["holdout", "rolling"] = "holdout"
    n_windows: int = 4
    in_sample_pct: float = 70.0
    max_workers: int | None = None


def expand_grid(spec: GridSpec) -> list[dict]:
    keys = ["long_triggers", "short_triggers", "atr_sl_mult", "rr_ratio", "exit_on_opposite", "trend_filter",
            "rsi_max", "mfi_rising_bars"]
    values = [spec.long_trigger_sets, spec.short_trigger_sets, spec.atr_sl_mult, spec.rr_ratio,
              spec.exit_on_opposite, spec.trend_filter, spec.rsi_max, spec.mfi_rising_bars]
    return [dict(zip(keys, combo)) for combo in itertools.product(*values)]


def count_combinations(spec: GridSpec) -> int:
    return len(spec.timeframes) * math.prod(len(v) for v in (
        spec.long_trigger_sets, spec.short_trigger_sets, spec.atr_sl_mult, spec.rr_ratio, spec.exit_on_opposite,
        spec.trend_filter, spec.rsi_max, spec.mfi_rising_bars))


def apply_params(base: BacktestConfig, params: dict) -> BacktestConfig:
    cfg = copy.deepcopy(base)
    cfg.strategy.long_triggers = list(params["long_triggers"])
    cfg.strategy.short_triggers = list(params["short_triggers"])
    cfg.exits.atr_sl_mult = params["atr_sl_mult"]
    cfg.exits.rr_ratio = params["rr_ratio"]
    cfg.exits.exit_on_opposite = params["exit_on_opposite"]
    cfg.strategy.filters.trend_filter = params["trend_filter"]
    cfg.strategy.filters.rsi_max = params["rsi_max"]
    cfg.strategy.filters.mfi_rising_bars = params["mfi_rising_bars"]
    return cfg


def windows(data: PreparedData, settings: OptimizeSettings) -> list[tuple[int, int, int]]:
    """Lista de (inicio, corte IS/OOS, fin) en índices de vela."""
    start, end = data.trade_start, len(data.df)
    k = 1 if settings.wf_mode == "holdout" else max(2, settings.n_windows)
    bounds = np.linspace(start, end, k + 1).round().astype(int)
    out = []
    for a, b in zip(bounds[:-1], bounds[1:]):
        cut = a + int(round((b - a) * settings.in_sample_pct / 100))
        out.append((int(a), int(cut), int(b)))
    return out


def combine(results: list[dict], capital: float, bpy: float) -> dict:
    """Une varios segmentos encadenando sus curvas de equity (capital compuesto)."""
    trades = [t for r in results for t in r["trades"]]
    curves, scale = [], 1.0
    for r in results:
        eq = r["equity"]
        curves.append(eq * scale)
        scale *= float(eq.iloc[-1]) / capital if len(eq) else 1.0
    equity = pd.concat(curves) if curves else pd.Series([capital])
    return compute_metrics(trades, equity, capital, bpy)


def _summary(m: dict) -> dict:
    return {k: m.get(k) for k in SUMMARY_KEYS}


def _objective_value(m: dict, objective: Objective, min_trades: int) -> float:
    if (m.get("trades") or 0) < min_trades:
        return -math.inf
    v = m.get(objective)
    if v is None:
        if objective == "profit_factor" and m.get("profit_factor_infinite"):
            return 1e6
        return -math.inf
    return float(v)


def evaluate_chunk(data: PreparedData, base: BacktestConfig, tf: str, combos: list[tuple[int, dict]],
                   settings: OptimizeSettings) -> list[dict]:
    """Evalúa un bloque de combinaciones sobre un timeframe (ejecutable en otro proceso)."""
    wins = windows(data, settings)
    capital = base.risk.initial_capital
    rows = []
    for combo_id, params in combos:
        cfg = apply_params(base, params)
        is_runs = [simulate(data, cfg, a, cut, "in_sample") for a, cut, _ in wins]
        oos_runs = [simulate(data, cfg, cut, b, "out_of_sample") for _, cut, b in wins]
        is_m = combine(is_runs, capital, data.bars_per_year)
        oos_m = combine(oos_runs, capital, data.bars_per_year)
        rows.append({
            "id": combo_id,
            "timeframe": tf,
            "params": params,
            "in_sample": _summary(is_m),
            "out_of_sample": _summary(oos_m),
            "is_window_scores": [_objective_value(r["metrics"], settings.objective,
                                                  max(1, settings.min_trades // len(wins))) for r in is_runs],
            "oos_window_metrics": [_summary(r["metrics"]) for r in oos_runs],
        })
    return rows


def _finalize(rows: list[dict], settings: OptimizeSettings) -> dict:
    obj = settings.objective
    for r in rows:
        is_v = _objective_value(r["in_sample"], obj, settings.min_trades)
        oos_v = _objective_value(r["out_of_sample"], obj, max(1, settings.min_trades // 3))
        r["valid"] = math.isfinite(is_v)
        r["is_score"] = clean(is_v)
        r["oos_score"] = clean(oos_v)
        r["degradation"] = clean(oos_v / is_v) if math.isfinite(is_v) and math.isfinite(oos_v) and is_v > 0 else None
        is_pf = r["in_sample"].get("profit_factor") or 0
        oos_pf = r["out_of_sample"].get("profit_factor") or 0
        r["overfit"] = bool(r["valid"] and (
            (is_pf > 1.2 and oos_pf < 1.0) or (r["degradation"] is not None and r["degradation"] < 0.5)))
    rows.sort(key=lambda r: (r["valid"], r["is_score"] if r["is_score"] is not None else -math.inf), reverse=True)
    for rank, r in enumerate(rows, 1):
        r["rank"] = rank

    walk_forward = None
    if settings.wf_mode == "rolling" and rows:
        n_w = len(rows[0]["is_window_scores"])
        per_window = []
        for w in range(n_w):
            best = max(rows, key=lambda r: r["is_window_scores"][w])
            per_window.append({"window": w, "best_id": best["id"], "timeframe": best["timeframe"],
                               "params": best["params"], "is_score": clean(best["is_window_scores"][w]),
                               "oos": best["oos_window_metrics"][w]})
        walk_forward = {"windows": per_window}
    for r in rows:
        r["is_window_scores"] = [clean(v) for v in r["is_window_scores"]]
    return {"rows": rows, "walk_forward": walk_forward}


def run_grid(
    datasets: dict[str, PreparedData],
    base: BacktestConfig,
    spec: GridSpec,
    settings: OptimizeSettings,
    progress: Callable[[int, int], None] | None = None,
    cancelled: Callable[[], bool] | None = None,
) -> dict:
    total = count_combinations(spec)
    if total > MAX_GRID_COMBINATIONS:
        raise ValueError(f"{total} combinaciones superan el máximo ({MAX_GRID_COMBINATIONS}). Reduce el grid.")
    combos = list(enumerate(expand_grid(spec)))
    chunk = 25
    tasks = [(tf, combos[i:i + chunk]) for tf in spec.timeframes for i in range(0, len(combos), chunk)]
    rows: list[dict] = []
    done = 0
    workers = settings.max_workers or max(1, (os.cpu_count() or 2) - 1)

    def tick(n):
        nonlocal done
        done += n
        if progress:
            progress(done, total)

    if total <= 50 or workers == 1:
        for tf, block in tasks:
            if cancelled and cancelled():
                break
            rows += evaluate_chunk(datasets[tf], base, tf, block, settings)
            tick(len(block))
    else:
        with ProcessPoolExecutor(max_workers=workers) as pool:
            futs = {pool.submit(evaluate_chunk, datasets[tf], base, tf, block, settings): len(block)
                    for tf, block in tasks}
            for fut in as_completed(futs):
                if cancelled and cancelled():
                    pool.shutdown(wait=False, cancel_futures=True)
                    break
                rows += fut.result()
                tick(futs[fut])
    for r in rows:  # id único por (timeframe, combinación)
        r["id"] = f"{r['timeframe']}-{r['id']}"
    out = _finalize(rows, settings)
    out["total_combinations"] = total
    out["evaluated"] = len(rows)
    out["objective"] = settings.objective
    out["wf_mode"] = settings.wf_mode
    return out
