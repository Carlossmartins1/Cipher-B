"""Traducción de "VuManChu B Divergences" (``docs/cipher_b.pine``) a Python.

Alcance: WaveTrend (wt1, wt2, wtVwap), puntos de compra/venta, RSI+MFI, RSI, Stoch RSI,
divergencias regulares/ocultas de WT (rangos principal y ``_add``), divergencias de RSI y Stoch
(desactivadas por defecto, como en el Pine) y el punto dorado (``wtGoldBuy``).

Omitido a propósito: Schaff Trend Cycle, colores MACD y Sommi flag/diamond. No intervienen en las
señales usadas por el backtester y el Sommi diamond usa ``security(..., lookahead_on)`` sobre velas
Heikin Ashi de un timeframe superior, lo que introduciría look-ahead en un backtest.

Look-ahead: los fractales de 5 velas evalúan el pivote ``t-2`` con las velas ``t-1`` y ``t``.
Todas las columnas booleanas están indexadas en la vela de CONFIRMACIÓN ``t`` (la que cierra el
fractal). El ``offset = -2`` del Pine es solo cosmético; ``pivot_time`` se devuelve únicamente
para dibujar, nunca para operar.
"""

from __future__ import annotations

from dataclasses import asdict, dataclass

import numpy as np
import pandas as pd

from indicators import pine
from indicators.pine import shift, truthy, valuewhen


@dataclass(frozen=True)
class CipherBParams:
    # WaveTrend
    wt_channel_len: int = 9
    wt_average_len: int = 12
    wt_ma_len: int = 3
    ob_level: float = 53
    ob_level2: float = 60
    ob_level3: float = 100
    os_level: float = -53
    os_level2: float = -60
    os_level3: float = -75
    # Divergencias WT
    wt_show_div: bool = True
    wt_div_ob_level: float = 45
    wt_div_os_level: float = -65
    wt_div_ob_level_add_show: bool = True
    wt_div_ob_level_add: float = 15
    wt_div_os_level_add: float = -40
    # RSI + MFI
    rsi_mfi_period: int = 60
    rsi_mfi_multiplier: float = 150
    rsi_mfi_pos_y: float = 2.5
    # "nan": fiel a Pine (high == low -> na, y la SMA de 60 queda na 60 barras).
    # "zero": trata la vela plana como 0 (útil en FX/futuros ilíquidos).
    mfi_zero_range: str = "nan"
    # RSI
    rsi_len: int = 14
    rsi_show_div: bool = False
    rsi_div_ob_level: float = 60
    rsi_div_os_level: float = 30
    # Stoch RSI
    stoch_use_log: bool = True
    stoch_avg: bool = False
    stoch_len: int = 14
    stoch_rsi_len: int = 14
    stoch_k_smooth: int = 3
    stoch_d_smooth: int = 3
    stoch_show_div: bool = False

    def to_dict(self) -> dict:
        return asdict(self)


def find_divs(
    src: np.ndarray,
    high: np.ndarray,
    low: np.ndarray,
    top_limit: float,
    bot_limit: float,
    use_limits: bool,
) -> dict[str, np.ndarray]:
    """``f_findDivs`` del Pine, línea a línea."""
    s0, s1, s2, s3, s4 = (shift(src, k) for k in range(5))
    is_top = (s4 < s2) & (s3 < s2) & (s2 > s1) & (s2 > s0)  # f_top_fractal
    is_bot = (s4 > s2) & (s3 > s2) & (s2 < s1) & (s2 < s0)  # f_bot_fractal
    # f_fractalize: top tiene prioridad (son mutuamente excluyentes de todos modos)
    fractalize_top = is_top
    fractalize_bot = ~is_top & is_bot

    top_ok = (s2 >= top_limit) if use_limits else np.ones_like(is_top)
    bot_ok = (s2 <= bot_limit) if use_limits else np.ones_like(is_bot)
    fractal_top = np.where(fractalize_top & top_ok, s2, np.nan)
    fractal_bot = np.where(fractalize_bot & bot_ok, s2, np.nan)
    ft, fb = truthy(fractal_top), truthy(fractal_bot)

    h2, l2 = shift(high, 2), shift(low, 2)
    high_prev = shift(valuewhen(ft, s2), 2)
    high_price = shift(valuewhen(ft, h2), 2)
    low_prev = shift(valuewhen(fb, s2), 2)
    low_price = shift(valuewhen(fb, l2), 2)

    return {
        "fractal_top": ft,
        "fractal_bot": fb,
        "low_prev": low_prev,
        "bear": ft & (h2 > high_price) & (s2 < high_prev),
        "bull": fb & (l2 < low_price) & (s2 > low_prev),
        "bear_hidden": ft & (h2 < high_price) & (s2 > high_prev),
        "bull_hidden": fb & (l2 > low_price) & (s2 < low_prev),
    }


def wavetrend(hlc3: np.ndarray, p: CipherBParams) -> dict[str, np.ndarray]:
    esa = pine.ema(hlc3, p.wt_channel_len)
    de = pine.ema(np.abs(hlc3 - esa), p.wt_channel_len)
    ci = pine.safe_div(hlc3 - esa, 0.015 * de)
    wt1 = pine.ema(ci, p.wt_average_len)
    wt2 = pine.sma(wt1, p.wt_ma_len)
    return {
        "wt1": wt1,
        "wt2": wt2,
        "wtVwap": wt1 - wt2,
        "wtOversold": wt2 <= p.os_level,
        "wtOverbought": wt2 >= p.ob_level,
        "wtCross": pine.cross(wt1, wt2),
        "wtCrossUp": (wt2 - wt1) <= 0,
        "wtCrossDown": (wt2 - wt1) >= 0,
    }


def rsi_mfi(o, h, l, c, p: CipherBParams) -> np.ndarray:
    rng = h - l
    raw = pine.safe_div(c - o, rng) * p.rsi_mfi_multiplier
    if p.mfi_zero_range == "zero":
        raw = np.where(rng == 0, 0.0, raw)
    elif p.mfi_zero_range != "nan":
        raise ValueError("mfi_zero_range debe ser 'nan' o 'zero'")
    return pine.sma(raw, p.rsi_mfi_period) - p.rsi_mfi_pos_y


def stoch_rsi(c: np.ndarray, p: CipherBParams) -> tuple[np.ndarray, np.ndarray]:
    src = np.log(c) if p.stoch_use_log else c
    r = pine.rsi(src, p.stoch_rsi_len)
    kk = pine.sma(pine.stoch(r, r, r, p.stoch_len), p.stoch_k_smooth)
    d1 = pine.sma(kk, p.stoch_d_smooth)
    k = (kk + d1) / 2 if p.stoch_avg else kk
    return k, d1


def compute_cipher_b(df: pd.DataFrame, params: CipherBParams | None = None) -> pd.DataFrame:
    """Calcula todas las series de Cipher B sobre un OHLC con índice temporal ordenado.

    Devuelve un DataFrame con el mismo índice. Cada valor en la fila ``t`` usa solo datos ``<= t``.
    """
    p = params or CipherBParams()
    o, h, l, c = (df[col].to_numpy(dtype=float) for col in ("open", "high", "low", "close"))
    if np.any(c <= 0):
        raise ValueError("close debe ser > 0 (Stoch RSI usa log(close))")
    hlc3 = (h + l + c) / 3.0

    out: dict[str, np.ndarray] = {}
    wt = wavetrend(hlc3, p)
    out.update(wt)

    rsi = pine.rsi(c, p.rsi_len)
    out["rsi"] = rsi
    out["rsiMFI"] = rsi_mfi(o, h, l, c, p)
    out["stochK"], out["stochD"] = stoch_rsi(c, p)

    wt2 = wt["wt2"]
    d_main = find_divs(wt2, h, l, p.wt_div_ob_level, p.wt_div_os_level, True)
    d_add = find_divs(wt2, h, l, p.wt_div_ob_level_add, p.wt_div_os_level_add, True)
    d_rsi = find_divs(rsi, h, l, p.rsi_div_ob_level, p.rsi_div_os_level, True)
    d_stoch = find_divs(out["stochK"], h, l, 0, 0, False)

    out["wtFractalTop"] = d_main["fractal_top"]
    out["wtFractalBot"] = d_main["fractal_bot"]
    out["wtBearDiv"] = d_main["bear"]
    out["wtBullDiv"] = d_main["bull"]
    out["wtBearDivHidden"] = d_main["bear_hidden"]
    out["wtBullDivHidden"] = d_main["bull_hidden"]
    out["wtBearDiv_add"] = d_add["bear"]
    out["wtBullDiv_add"] = d_add["bull"]
    out["wtLow_prev"] = d_main["low_prev"]
    out["rsiBearDiv"] = d_rsi["bear"]
    out["rsiBullDiv"] = d_rsi["bull"]
    out["stochBearDiv"] = d_stoch["bear"]
    out["stochBullDiv"] = d_stoch["bull"]

    # Puntos grandes verde / rojo
    out["buySignal"] = wt["wtCross"] & wt["wtCrossUp"] & wt["wtOversold"]
    out["sellSignal"] = wt["wtCross"] & wt["wtCrossDown"] & wt["wtOverbought"]

    add_show = p.wt_div_ob_level_add_show
    out["buySignalDiv"] = (
        (p.wt_show_div & d_main["bull"])
        | (p.wt_show_div & add_show & d_add["bull"])
        | (p.stoch_show_div & d_stoch["bull"])
        | (p.rsi_show_div & d_rsi["bull"])
    )
    out["sellSignalDiv"] = (
        (p.wt_show_div & d_main["bear"])
        | (p.wt_show_div & add_show & d_add["bear"])
        | (p.stoch_show_div & d_stoch["bear"])
        | (p.rsi_show_div & d_rsi["bear"])
    )

    # Punto dorado
    last_rsi = shift(valuewhen(d_main["fractal_bot"], shift(rsi, 2)), 2)
    low_prev = d_main["low_prev"]
    out["lastRsi"] = last_rsi
    out["wtGoldBuy"] = (
        ((p.wt_show_div & d_main["bull"]) | (p.rsi_show_div & d_rsi["bull"]))
        & (low_prev <= p.os_level3)
        & (wt2 > p.os_level3)
        & ((low_prev - wt2) <= -5)
        & (last_rsi < 30)
    )

    res = pd.DataFrame(out, index=df.index)
    # Tiempo del pivote (t-2): SOLO informativo para dibujar con offset -2 como TradingView.
    res["pivot_time"] = pd.Series(df.index, index=df.index).shift(2)
    valid = ~np.isnan(wt2) & ~np.isnan(out["stochK"]) & ~np.isnan(rsi)
    res.attrs["warmup_bars"] = int(np.argmax(valid)) if valid.any() else len(df)
    res.attrs["params"] = p.to_dict()
    return res


SIGNAL_COLUMNS = (
    "buySignal",
    "sellSignal",
    "wtGoldBuy",
    "wtBullDiv",
    "wtBearDiv",
    "wtBullDiv_add",
    "wtBearDiv_add",
    "buySignalDiv",
    "sellSignalDiv",
)
