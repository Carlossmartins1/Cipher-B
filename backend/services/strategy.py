"""Reglas de entrada configurables sobre las señales de Cipher B.

Todas las condiciones se evalúan al CIERRE de la vela ``t`` usando solo datos ``<= t``; el
backtester ejecuta la entrada en el ``open`` de ``t+1``.
"""

from __future__ import annotations

from dataclasses import dataclass, field
from typing import Literal

import numpy as np
import pandas as pd

from indicators import pine

LONG_TRIGGERS = ("buySignal", "wtGoldBuy", "wtBullDiv", "wtBullDiv_add", "buySignalDiv")
SHORT_TRIGGERS = ("sellSignal", "wtBearDiv", "wtBearDiv_add", "sellSignalDiv")


@dataclass
class FilterConfig:
    """Filtros definidos para LARGOS. Para cortos se aplican en espejo si ``mirror_for_short``:
    RSI/Stoch -> 100 - x, MFI -> -x, pendiente ascendente -> descendente, close > EMA -> close < EMA."""

    rsi_min: float | None = None
    rsi_max: float | None = None
    stoch_k_min: float | None = None
    stoch_k_max: float | None = None
    mfi_min: float | None = None
    mfi_max: float | None = None
    mfi_rising_bars: int = 0  # 0 = desactivado; N -> rsiMFI[t] > rsiMFI[t-N]
    trend_filter: bool = False
    trend_ema_len: int = 200
    mirror_for_short: bool = True


@dataclass
class StrategyConfig:
    direction: Literal["long", "short", "both"] = "long"
    long_triggers: list[str] = field(default_factory=lambda: ["buySignal"])
    short_triggers: list[str] = field(default_factory=lambda: ["sellSignal"])
    trigger_mode: Literal["any", "all"] = "any"
    # Con trigger_mode="all": cada trigger debe haber ocurrido en las últimas W velas (W=0 -> misma vela)
    confluence_window: int = 0
    filters: FilterConfig = field(default_factory=FilterConfig)


def _recent(x: np.ndarray, window: int) -> np.ndarray:
    if window <= 0:
        return x
    return pd.Series(x.astype(float)).rolling(window + 1, min_periods=1).max().to_numpy() > 0


def _triggers(cb: pd.DataFrame, names: list[str], mode: str, window: int, allowed: tuple[str, ...]) -> np.ndarray:
    n = len(cb)
    if not names:
        return np.zeros(n, dtype=bool)
    unknown = [t for t in names if t not in allowed]
    if unknown:
        raise ValueError(f"Triggers no válidos: {unknown}. Permitidos: {allowed}")
    arrays = [cb[t].to_numpy(dtype=bool) for t in names]
    now_any = np.logical_or.reduce(arrays)
    if mode == "any":
        return now_any
    # "all": confluencia dentro de la ventana y al menos uno dispara en esta vela (evita re-entradas)
    return np.logical_and.reduce([_recent(a, window) for a in arrays]) & now_any


def _between(x: np.ndarray, lo: float | None, hi: float | None) -> np.ndarray:
    ok = ~np.isnan(x)
    if lo is not None:
        ok &= x >= lo
    if hi is not None:
        ok &= x <= hi
    return ok


def _filters(cb: pd.DataFrame, close: np.ndarray, ema_trend: np.ndarray | None, f: FilterConfig,
             short: bool) -> np.ndarray:
    rsi = cb["rsi"].to_numpy(dtype=float)
    k = cb["stochK"].to_numpy(dtype=float)
    mfi = cb["rsiMFI"].to_numpy(dtype=float)
    mirror = short and f.mirror_for_short
    if mirror:
        rsi, k, mfi = 100 - rsi, 100 - k, -mfi
    ok = np.ones(len(cb), dtype=bool)
    if f.rsi_min is not None or f.rsi_max is not None:
        ok &= _between(rsi, f.rsi_min, f.rsi_max)
    if f.stoch_k_min is not None or f.stoch_k_max is not None:
        ok &= _between(k, f.stoch_k_min, f.stoch_k_max)
    if f.mfi_min is not None or f.mfi_max is not None:
        ok &= _between(mfi, f.mfi_min, f.mfi_max)
    if f.mfi_rising_bars > 0:
        ok &= mfi > pine.shift(mfi, f.mfi_rising_bars)  # NaN -> False
    if f.trend_filter:
        assert ema_trend is not None
        ok &= (close < ema_trend) if (short and f.mirror_for_short) else (close > ema_trend)
    return ok


def build_entry_signals(df: pd.DataFrame, cb: pd.DataFrame, cfg: StrategyConfig) -> tuple[np.ndarray, np.ndarray]:
    """Devuelve (long_entries, short_entries) como arrays bool alineados con ``df``."""
    close = df["close"].to_numpy(dtype=float)
    ema_trend = pine.ema(close, cfg.filters.trend_ema_len) if cfg.filters.trend_filter else None
    n = len(df)
    long_sig = np.zeros(n, dtype=bool)
    short_sig = np.zeros(n, dtype=bool)
    if cfg.direction in ("long", "both"):
        long_sig = _triggers(cb, cfg.long_triggers, cfg.trigger_mode, cfg.confluence_window, LONG_TRIGGERS)
        long_sig &= _filters(cb, close, ema_trend, cfg.filters, short=False)
    if cfg.direction in ("short", "both"):
        short_sig = _triggers(cb, cfg.short_triggers, cfg.trigger_mode, cfg.confluence_window, SHORT_TRIGGERS)
        short_sig &= _filters(cb, close, ema_trend, cfg.filters, short=True)
    return long_sig, short_sig
