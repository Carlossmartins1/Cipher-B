"""Simulación de Montecarlo sobre la secuencia de trades de un backtest.

Entrada: el retorno de cada trade sobre el equity previo (``ret_on_equity``), así que cada curva
simulada se compone igual que el backtest real: ``E_k = E_{k-1} * (1 + r_k)``.

Métodos:
- ``permutation``: baraja el orden de los trades. Con retornos compuestos el producto es conmutativo,
  así que el CAPITAL FINAL ES IDÉNTICO en todas las simulaciones; solo cambian el camino y el
  Max Drawdown. Útil para la distribución de drawdowns.
- ``bootstrap``: remuestreo con reemplazo. Varía también el capital final (por defecto).
- ``skip_prob`` (opcional): omite cada trade con esa probabilidad para estresar el resultado.

Percentiles: P5 = peor escenario para capital final; para drawdown se reporta la MAGNITUD (en
positivo), así que P95 = peor escenario.
"""

from __future__ import annotations

from dataclasses import dataclass
from typing import Literal

import numpy as np

from core.config import MC_MAX_SIMS, MC_MIN_SIMS, MC_SAMPLE_CURVES

PERCENTILES = (5, 25, 50, 75, 95)


@dataclass
class MonteCarloConfig:
    n_sims: int = 1000
    method: Literal["bootstrap", "permutation"] = "bootstrap"
    ruin_threshold_pct: float = 30.0  # ruina = tocar -30% del capital inicial en algún momento
    skip_prob: float = 0.0
    seed: int | None = 42
    sample_curves: int = MC_SAMPLE_CURVES
    max_points: int = 400


def _downsample_idx(n_points: int, max_points: int) -> np.ndarray:
    if n_points <= max_points:
        return np.arange(n_points)
    return np.unique(np.linspace(0, n_points - 1, max_points).round().astype(int))


def _pct_dict(values: np.ndarray) -> dict[str, float]:
    p = np.percentile(values, PERCENTILES)
    return {f"p{q}": float(v) for q, v in zip(PERCENTILES, p)}


def _max_dd_magnitude(equity: np.ndarray) -> np.ndarray:
    """Max drawdown (fracción positiva) por fila."""
    peak = np.maximum.accumulate(equity, axis=-1)
    return -np.min(equity / peak - 1.0, axis=-1)


def run_montecarlo(trade_returns, initial_capital: float, cfg: MonteCarloConfig | None = None) -> dict:
    cfg = cfg or MonteCarloConfig()
    if not MC_MIN_SIMS <= cfg.n_sims <= MC_MAX_SIMS:
        raise ValueError(f"n_sims debe estar entre {MC_MIN_SIMS} y {MC_MAX_SIMS}")
    if cfg.method not in ("bootstrap", "permutation"):
        raise ValueError("method debe ser 'bootstrap' o 'permutation'")
    r = np.asarray(trade_returns, dtype=float)
    n = r.size
    if n == 0:
        return {"available": False, "reason": "El backtest no generó operaciones", "n_trades": 0}

    rng = np.random.default_rng(cfg.seed)
    if cfg.method == "bootstrap":
        sims = r[rng.integers(0, n, size=(cfg.n_sims, n))]
    else:
        sims = rng.permuted(np.broadcast_to(r, (cfg.n_sims, n)).copy(), axis=1)
    if cfg.skip_prob > 0:
        sims = np.where(rng.random(sims.shape) < cfg.skip_prob, 0.0, sims)

    growth = np.cumprod(1.0 + sims, axis=1)
    equity = np.empty((cfg.n_sims, n + 1))
    equity[:, 0] = initial_capital
    equity[:, 1:] = initial_capital * growth
    equity = np.maximum(equity, 0.0)

    real = np.concatenate([[initial_capital], initial_capital * np.cumprod(1.0 + r)])
    final = equity[:, -1]
    dd = _max_dd_magnitude(np.maximum(equity, 1e-12))
    ruin_level = initial_capital * (1 - cfg.ruin_threshold_pct / 100)
    ruined = (equity <= ruin_level).any(axis=1)

    pts = _downsample_idx(n + 1, cfg.max_points)
    bands = np.percentile(equity[:, pts], PERCENTILES, axis=0)
    sample = equity[: min(cfg.sample_curves, cfg.n_sims)][:, pts]
    hist_counts, hist_edges = np.histogram(dd * 100, bins=30)

    return {
        "available": True,
        "method": cfg.method,
        "n_sims": cfg.n_sims,
        "n_trades": n,
        "seed": cfg.seed,
        "final_equity_invariant": cfg.method == "permutation" and cfg.skip_prob == 0,
        "x": pts.tolist(),  # nº de trade de cada punto
        "real_curve": real[pts].tolist(),
        "sample_curves": sample.round(2).tolist(),
        "bands": {f"p{q}": bands[i].tolist() for i, q in enumerate(PERCENTILES)},
        "final_equity": _pct_dict(final),
        "total_return_pct": _pct_dict((final / initial_capital - 1) * 100),
        "max_drawdown_pct": _pct_dict(dd * 100),
        "real_final_equity": float(real[-1]),
        "real_max_drawdown_pct": float(_max_dd_magnitude(real) * 100),
        "ruin_threshold_pct": cfg.ruin_threshold_pct,
        "probability_of_ruin_pct": float(ruined.mean() * 100),
        "probability_of_loss_pct": float((final < initial_capital).mean() * 100),
        "drawdown_histogram": {"counts": hist_counts.tolist(), "edges": hist_edges.tolist()},
    }
