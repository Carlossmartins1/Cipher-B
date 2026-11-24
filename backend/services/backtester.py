"""Motor de backtesting realista para estrategias Cipher B.

Reglas (CLAUDE.md):
- La señal se confirma al cierre de ``t``; la orden se ejecuta al ``open`` de ``t+1``.
- Stop-Loss = ``atr_sl_mult * ATR(14)[t]``; Take-Profit = ``rr_ratio * distancia_SL`` (opcional);
  salida opcional por señal contraria (ejecutada al ``open`` siguiente a la señal).
- Si una misma vela toca SL y TP se asume el SL (pesimista). Gaps más allá del SL se ejecutan al open.
- Fricción: comisión por lado sobre el nocional, slippage adverso en cada ejecución y
  funding/swap diario por cada día completo de 24h si la operación supera las 24h.
- Un único trade abierto a la vez; sizing por riesgo fijo del equity actual (interés compuesto).
- Validación: corte temporal In-Sample (70%) / Out-of-Sample (30%) con backtests independientes.
"""

from __future__ import annotations

import math
from dataclasses import asdict, dataclass, field

import numpy as np
import pandas as pd

from indicators import pine
from indicators.cipher_b import CipherBParams, compute_cipher_b
from services.data_loader import bars_per_year
from services.metrics import compute_metrics
from services.strategy import StrategyConfig, build_entry_signals

_SCAN_CHUNK = 512


@dataclass
class CostConfig:
    commission_pct: float = 0.04  # % por lado
    slippage_pct: float = 0.02  # % por ejecución
    swap_long_daily_pct: float = 0.03  # % del nocional por día (si > 24h)
    swap_short_daily_pct: float = 0.03


@dataclass
class RiskConfig:
    initial_capital: float = 10_000.0
    risk_pct: float = 1.0  # % del equity arriesgado por operación
    max_leverage: float = 10.0


@dataclass
class ExitConfig:
    atr_len: int = 14
    atr_sl_mult: float = 1.5
    use_take_profit: bool = True
    rr_ratio: float = 2.0
    exit_on_opposite: bool = False
    exit_long_on: list[str] = field(default_factory=lambda: ["sellSignal"])
    exit_short_on: list[str] = field(default_factory=lambda: ["buySignal"])


@dataclass
class BacktestConfig:
    strategy: StrategyConfig = field(default_factory=StrategyConfig)
    exits: ExitConfig = field(default_factory=ExitConfig)
    costs: CostConfig = field(default_factory=CostConfig)
    risk: RiskConfig = field(default_factory=RiskConfig)
    in_sample_pct: float = 70.0


@dataclass
class PreparedData:
    """OHLC + indicadores precalculados (reutilizable entre combinaciones del grid)."""

    df: pd.DataFrame
    cb: pd.DataFrame
    atr: dict[int, np.ndarray]
    trade_start: int  # primer índice operable (tras warm-up / fecha de inicio pedida)
    bars_per_year: float
    tf_seconds: int

    def get_atr(self, n: int) -> np.ndarray:
        if n not in self.atr:
            self.atr[n] = pine.atr(self.df["high"].to_numpy(), self.df["low"].to_numpy(),
                                   self.df["close"].to_numpy(), n)
        return self.atr[n]


def prepare(df: pd.DataFrame, trade_from: pd.Timestamp | None = None, params: CipherBParams | None = None,
            tf_seconds: int | None = None) -> PreparedData:
    cb = compute_cipher_b(df, params)
    start = cb.attrs["warmup_bars"]
    if trade_from is not None:
        start = max(start, int(df.index.searchsorted(trade_from)))
    if tf_seconds is None:
        tf_seconds = int(pd.Series(df.index).diff().median().total_seconds()) if len(df) > 1 else 3600
    bpy = bars_per_year(df.index[start:])
    return PreparedData(df=df, cb=cb, atr={}, trade_start=start, bars_per_year=bpy, tf_seconds=tf_seconds)


def _first_hit(mask_fn, start: int, end: int) -> int:
    """Primer índice en [start, end) donde ``mask_fn(lo, hi)`` es cierto, o -1. Escaneo por bloques."""
    lo = start
    while lo < end:
        hi = min(lo + _SCAN_CHUNK, end)
        idx = np.flatnonzero(mask_fn(lo, hi))
        if idx.size:
            return lo + int(idx[0])
        lo = hi
    return -1


def simulate(data: PreparedData, cfg: BacktestConfig, start: int, end: int, segment: str = "full") -> dict:
    """Ejecuta el backtest sobre las velas [start, end). Cierra posiciones abiertas en ``end - 1``."""
    df, cb = data.df, data.cb
    o = df["open"].to_numpy(dtype=float)
    h = df["high"].to_numpy(dtype=float)
    l = df["low"].to_numpy(dtype=float)
    c = df["close"].to_numpy(dtype=float)
    times = df.index
    tf = pd.Timedelta(seconds=data.tf_seconds)
    ex, costs, risk = cfg.exits, cfg.costs, cfg.risk
    atr = data.get_atr(ex.atr_len)
    long_sig, short_sig = build_entry_signals(df, cb, cfg.strategy)
    exit_long = np.logical_or.reduce([cb[s].to_numpy(dtype=bool) for s in ex.exit_long_on]) \
        if ex.exit_on_opposite and ex.exit_long_on else np.zeros(len(df), dtype=bool)
    exit_short = np.logical_or.reduce([cb[s].to_numpy(dtype=bool) for s in ex.exit_short_on]) \
        if ex.exit_on_opposite and ex.exit_short_on else np.zeros(len(df), dtype=bool)

    comm = costs.commission_pct / 100
    slip = costs.slippage_pct / 100
    equity = risk.initial_capital
    eq_curve = np.full(end - start, np.nan)
    trades: list[dict] = []
    t = start

    while t < end - 1 and equity > 0:
        go_long, go_short = bool(long_sig[t]), bool(short_sig[t])
        if go_long == go_short or math.isnan(atr[t]) or atr[t] <= 0:  # nada, o señales opuestas a la vez
            t += 1
            continue
        d = 1 if go_long else -1
        e = t + 1
        raw_entry = o[e]
        entry = raw_entry * (1 + d * slip)
        stop_dist = ex.atr_sl_mult * atr[t]
        sl = entry - d * stop_dist
        tp = entry + d * ex.rr_ratio * stop_dist if ex.use_take_profit else None
        risk_amount = equity * risk.risk_pct / 100
        # Pérdida por unidad si salta el SL, incluyendo comisiones y slippage de salida estimados
        loss_per_unit = stop_dist + entry * (2 * comm + slip)
        size = risk_amount / loss_per_unit
        size = min(size, equity * risk.max_leverage / entry)
        opp = exit_long if d == 1 else exit_short

        # --- buscar la salida ---
        if d == 1:
            sl_mask = lambda a, b: l[a:b] <= sl
            tp_mask = (lambda a, b: h[a:b] >= tp) if tp is not None else None
        else:
            sl_mask = lambda a, b: h[a:b] >= sl
            tp_mask = (lambda a, b: l[a:b] <= tp) if tp is not None else None
        j_sl = _first_hit(sl_mask, e, end)
        j_tp = _first_hit(tp_mask, e, end) if tp_mask else -1
        # Señal contraria en el cierre de j (j >= e) -> salida en open[j+1]; requiere j+1 < end
        j_opp = _first_hit(lambda a, b: opp[a:b], e, end - 1) if ex.exit_on_opposite else -1

        # Prioridad dentro de una misma vela x: la salida por señal ocurre en open[x] (antes que
        # cualquier toque intrabar); entre SL y TP se asume el SL (pesimista).
        candidates = []
        if j_opp >= 0:
            candidates.append((j_opp + 1, 0, "signal"))
        if j_sl >= 0:
            candidates.append((j_sl, 1, "stop_loss"))
        if j_tp >= 0:
            candidates.append((j_tp, 2, "take_profit"))
        if candidates:
            x, _, reason = min(candidates)
        else:
            x, reason = end - 1, "end_of_data"

        if reason == "signal":
            raw_exit = o[x]
            exit_time = times[x]
            next_t = x - 1  # la vela de la señal: permite revertir en el mismo open
        elif reason == "end_of_data":
            raw_exit = c[x]
            exit_time = times[x] + tf
            next_t = end
        else:
            level = sl if reason == "stop_loss" else tp
            gap = x > e and ((d == 1 and ((reason == "stop_loss" and o[x] <= sl) or
                                          (reason == "take_profit" and o[x] >= tp))) or
                             (d == -1 and ((reason == "stop_loss" and o[x] >= sl) or
                                           (reason == "take_profit" and o[x] <= tp))))
            raw_exit = o[x] if gap else level
            exit_time = times[x] + tf  # momento exacto intrabar desconocido: cierre de la vela (conservador)
            next_t = x
        exit_px = raw_exit * (1 - d * slip)

        gross = d * size * (exit_px - entry)
        fees = comm * size * (entry + exit_px)
        held = exit_time - times[e]
        days = int(held / pd.Timedelta(hours=24)) if held > pd.Timedelta(hours=24) else 0
        swap_rate = (costs.swap_long_daily_pct if d == 1 else costs.swap_short_daily_pct) / 100
        funding = size * entry * swap_rate * days
        net = gross - fees - funding
        equity_before = equity

        # Curva mark-to-market durante el trade
        seg = slice(e - start, x - start)
        eq_curve[seg] = equity_before + d * size * (c[e:x] - entry) - comm * size * entry
        equity = equity_before + net
        eq_curve[x - start] = equity

        trades.append({
            "segment": segment,
            "direction": "long" if d == 1 else "short",
            "signal_time": times[t].isoformat(),
            "entry_time": times[e].isoformat(),
            "entry_price": entry,
            "exit_time": exit_time.isoformat(),
            "exit_price": exit_px,
            "exit_reason": reason,
            "stop_loss": sl,
            "take_profit": tp,
            "size": size,
            "notional": size * entry,
            "pnl": net,
            "gross_pnl": gross,
            "fees": fees,
            "funding": funding,
            "slippage_cost": size * (abs(entry - raw_entry) + abs(exit_px - raw_exit)),
            "r_multiple": net / risk_amount if risk_amount > 0 else 0.0,
            "ret_on_equity": net / equity_before,
            "equity_after": equity,
            "bars_held": x - e if reason == "signal" else x - e + 1,
            "days_held": held / pd.Timedelta(days=1),
        })
        t = max(next_t, t + 1)

    eq = pd.Series(eq_curve, index=df.index[start:end]).ffill().fillna(risk.initial_capital)
    metrics = compute_metrics(trades, eq, risk.initial_capital, data.bars_per_year)
    return {"trades": trades, "equity": eq, "metrics": metrics}


def split_index(data: PreparedData, in_sample_pct: float) -> int:
    n = len(data.df) - data.trade_start
    return data.trade_start + int(round(n * in_sample_pct / 100))


def run_backtest(data: PreparedData, cfg: BacktestConfig) -> dict:
    """Backtest completo + IS/OOS independientes."""
    n = len(data.df)
    cut = split_index(data, cfg.in_sample_pct)
    full = simulate(data, cfg, data.trade_start, n, "full")
    is_res = simulate(data, cfg, data.trade_start, cut, "in_sample")
    oos_res = simulate(data, cfg, cut, n, "out_of_sample")
    split_time = data.df.index[cut] if cut < n else data.df.index[-1]
    for tr in full["trades"]:
        tr["segment"] = "in_sample" if pd.Timestamp(tr["entry_time"]) < split_time else "out_of_sample"
    return {
        "full": full,
        "in_sample": is_res,
        "out_of_sample": oos_res,
        "split_time": split_time.isoformat(),
    }


def config_to_dict(cfg: BacktestConfig) -> dict:
    return asdict(cfg)
