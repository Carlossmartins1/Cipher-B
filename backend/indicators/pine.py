"""Primitivas con semántica exacta de Pine Script v4/v5.

Convenciones:
- Todas las funciones reciben/devuelven ``np.ndarray`` de float (NaN == ``na`` de Pine).
- ``shift(x, k)`` equivale al operador histórico ``x[k]`` de Pine.
- Las comparaciones con NaN devuelven ``False`` (como en Pine).
- Una serie float usada como condición es verdadera solo si no es NaN y es distinta de 0 (``truthy``).

Todas las funciones son causales: el valor en ``t`` solo depende de datos en ``<= t``.
"""

from __future__ import annotations

import numpy as np
import pandas as pd


def as_float(x) -> np.ndarray:
    return np.asarray(x, dtype=float)


def shift(x: np.ndarray, k: int, fill=np.nan) -> np.ndarray:
    """Operador ``x[k]`` de Pine (valor de hace k barras)."""
    x = np.asarray(x)
    if k == 0:
        return x.copy()
    if x.dtype == bool:
        out = np.full(x.shape, False)
    else:
        out = np.full(x.shape, fill, dtype=float)
    out[k:] = x[:-k]
    return out


def truthy(x: np.ndarray) -> np.ndarray:
    """Conversión float -> bool de Pine: ``na`` y 0 son falsos."""
    x = as_float(x)
    return ~np.isnan(x) & (x != 0)


def safe_div(num: np.ndarray, den: np.ndarray) -> np.ndarray:
    """División de Pine: dividir por 0 (o por na) devuelve na."""
    num, den = as_float(num), as_float(den)
    out = np.full(num.shape, np.nan)
    ok = ~np.isnan(den) & (den != 0)
    np.divide(num, den, out=out, where=ok)
    return out


def sma(x: np.ndarray, n: int) -> np.ndarray:
    """``ta.sma``: na mientras la ventana de ``n`` barras contenga algún na."""
    return pd.Series(as_float(x)).rolling(n, min_periods=n).mean().to_numpy()


def _recursive_ma(x: np.ndarray, n: int, alpha: float) -> np.ndarray:
    """Implementación común de ``pine_ema``/``pine_rma`` (manual de Pine):

        sum := na(sum[1]) ? ta.sma(src, length) : alpha * src + (1 - alpha) * nz(sum[1])

    La semilla es la SMA de los primeros ``n`` valores válidos; si aparece un na a mitad de
    serie, el resultado vuelve a ser na y se re-siembra con la SMA (comportamiento de Pine).
    """
    x = as_float(x)
    seed = sma(x, n)
    out = np.full(x.shape, np.nan)
    prev = np.nan
    for i in range(x.shape[0]):
        if np.isnan(prev):
            val = seed[i]
        else:
            val = alpha * x[i] + (1.0 - alpha) * prev
        out[i] = val
        prev = val
    return out


def ema(x: np.ndarray, n: int) -> np.ndarray:
    return _recursive_ma(x, n, 2.0 / (n + 1))


def rma(x: np.ndarray, n: int) -> np.ndarray:
    return _recursive_ma(x, n, 1.0 / n)


def rsi(x: np.ndarray, n: int) -> np.ndarray:
    """``ta.rsi`` (Wilder). ``down == 0 -> 100``, ``up == 0 -> 0``."""
    x = as_float(x)
    prev = shift(x, 1)
    change = x - prev
    up = rma(np.where(np.isnan(change), np.nan, np.maximum(change, 0.0)), n)
    down = rma(np.where(np.isnan(change), np.nan, np.maximum(-change, 0.0)), n)
    out = np.full(x.shape, np.nan)
    valid = ~np.isnan(up) & ~np.isnan(down)
    with np.errstate(divide="ignore", invalid="ignore"):
        res = 100.0 - 100.0 / (1.0 + up / down)
    out[valid] = res[valid]
    out[valid & (down == 0)] = 100.0
    out[valid & (up == 0) & (down != 0)] = 0.0
    return out


def highest(x: np.ndarray, n: int) -> np.ndarray:
    return pd.Series(as_float(x)).rolling(n, min_periods=n).max().to_numpy()


def lowest(x: np.ndarray, n: int) -> np.ndarray:
    return pd.Series(as_float(x)).rolling(n, min_periods=n).min().to_numpy()


def stoch(src: np.ndarray, high: np.ndarray, low: np.ndarray, n: int) -> np.ndarray:
    """``ta.stoch``: 100 * (src - lowest(low)) / (highest(high) - lowest(low)); rango 0 -> na."""
    ll = lowest(low, n)
    hh = highest(high, n)
    return 100.0 * safe_div(as_float(src) - ll, hh - ll)


def crossover(a: np.ndarray, b: np.ndarray) -> np.ndarray:
    a, b = as_float(a), as_float(b)
    return (a > b) & (shift(a, 1) <= shift(b, 1))


def crossunder(a: np.ndarray, b: np.ndarray) -> np.ndarray:
    a, b = as_float(a), as_float(b)
    return (a < b) & (shift(a, 1) >= shift(b, 1))


def cross(a: np.ndarray, b: np.ndarray) -> np.ndarray:
    """``cross(a, b)``: a y b se han cruzado en cualquier dirección en esta barra."""
    return crossover(a, b) | crossunder(a, b)


def valuewhen(cond: np.ndarray, src: np.ndarray, occurrence: int = 0) -> np.ndarray:
    """``valuewhen(cond, src, 0)``: valor de ``src`` en la última barra (<= t) con ``cond`` cierta.

    Si ``src`` era na en esa barra, el resultado es na (no se salta a una ocurrencia anterior).
    """
    if occurrence != 0:
        raise NotImplementedError("Solo se usa occurrence=0 en Cipher B")
    cond = np.asarray(cond, dtype=bool)
    src = as_float(src)
    idx = np.where(cond, np.arange(cond.shape[0]), -1)
    idx = np.maximum.accumulate(idx) if idx.size else idx
    out = np.full(src.shape, np.nan)
    has = idx >= 0
    out[has] = src[idx[has]]
    return out


def true_range(high: np.ndarray, low: np.ndarray, close: np.ndarray) -> np.ndarray:
    """``ta.tr``: en la primera barra (sin close previo) usa high - low."""
    high, low, close = as_float(high), as_float(low), as_float(close)
    prev_close = shift(close, 1)
    tr = np.maximum.reduce([high - low, np.abs(high - prev_close), np.abs(low - prev_close)])
    first = np.isnan(prev_close)
    tr[first] = (high - low)[first]
    return tr


def atr(high: np.ndarray, low: np.ndarray, close: np.ndarray, n: int = 14) -> np.ndarray:
    """``ta.atr``: RMA de Wilder del true range."""
    return rma(true_range(high, low, close), n)
