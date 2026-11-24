"""Métricas de rendimiento a partir de la lista de trades y la curva de equity por vela."""

from __future__ import annotations

import math

import numpy as np
import pandas as pd


def clean(x):
    """Convierte NaN/inf a None para JSON."""
    if x is None:
        return None
    if isinstance(x, (np.floating, float)):
        return None if not math.isfinite(float(x)) else float(x)
    if isinstance(x, np.integer):
        return int(x)
    return x


def max_drawdown(equity: np.ndarray) -> float:
    """Max drawdown como fracción negativa (p. ej. -0.25 = -25%)."""
    equity = np.asarray(equity, dtype=float)
    if equity.size == 0:
        return 0.0
    peak = np.maximum.accumulate(equity)
    return float(np.min(equity / peak - 1.0))


def compute_metrics(trades: list[dict], equity: pd.Series, initial_capital: float,
                    bars_per_year: float) -> dict:
    n = len(trades)
    pnl = np.array([t["pnl"] for t in trades], dtype=float)
    r = np.array([t["r_multiple"] for t in trades], dtype=float)
    wins = pnl[pnl > 0]
    losses = pnl[pnl <= 0]
    gross_profit = float(wins.sum())
    gross_loss = float(-losses.sum())
    final = float(equity.iloc[-1]) if len(equity) else initial_capital
    total_return = final / initial_capital - 1.0

    eq = equity.to_numpy(dtype=float)
    rets = np.diff(eq) / eq[:-1] if eq.size > 1 else np.array([])
    sharpe = sortino = float("nan")
    if rets.size > 1 and np.std(rets) > 0 and math.isfinite(bars_per_year):
        sharpe = float(np.mean(rets) / np.std(rets, ddof=1) * math.sqrt(bars_per_year))
        downside = rets[rets < 0]
        if downside.size > 1:
            dd_std = math.sqrt(float(np.mean(np.minimum(rets, 0) ** 2)))
            if dd_std > 0:
                sortino = float(np.mean(rets) / dd_std * math.sqrt(bars_per_year))
    years = len(eq) / bars_per_year if math.isfinite(bars_per_year) and bars_per_year > 0 else float("nan")
    cagr = (final / initial_capital) ** (1 / years) - 1 if years and years > 0 and final > 0 else float("nan")
    mdd = max_drawdown(eq) if eq.size else 0.0
    bars_in = sum(t["bars_held"] for t in trades)

    return {k: clean(v) for k, v in {
        "trades": n,
        "win_rate": len(wins) / n if n else float("nan"),
        "profit_factor": gross_profit / gross_loss if gross_loss > 0 else float("nan"),
        "profit_factor_infinite": bool(n and gross_loss == 0 and gross_profit > 0),
        "expectancy": float(pnl.mean()) if n else float("nan"),
        "expectancy_r": float(r.mean()) if n else float("nan"),
        "avg_win": float(wins.mean()) if wins.size else float("nan"),
        "avg_loss": float(losses.mean()) if losses.size else float("nan"),
        "gross_profit": gross_profit,
        "gross_loss": gross_loss,
        "total_return": total_return,
        "final_equity": final,
        "cagr": cagr,
        "max_drawdown": mdd,
        "sharpe": sharpe,
        "sortino": sortino,
        "calmar": cagr / abs(mdd) if mdd < 0 and math.isfinite(cagr) else float("nan"),
        "exposure": bars_in / len(eq) if len(eq) else float("nan"),
        "avg_bars_held": float(np.mean([t["bars_held"] for t in trades])) if n else float("nan"),
        "total_fees": float(sum(t["fees"] for t in trades)),
        "total_funding": float(sum(t["funding"] for t in trades)),
        "total_slippage": float(sum(t["slippage_cost"] for t in trades)),
        "long_trades": sum(1 for t in trades if t["direction"] == "long"),
        "short_trades": sum(1 for t in trades if t["direction"] == "short"),
    }.items()}
