"""Validación de la traducción de Cipher B contra la lógica de ``docs/cipher_b.pine``.

Además de casos construidos a mano, se compara la versión vectorizada con una implementación de
referencia que ejecuta el Pine "vela a vela" (como el motor de TradingView), manteniendo el estado de
``valuewhen`` y el operador histórico ``[k]`` de forma literal.
"""

import math

import numpy as np
import pandas as pd
import pytest

from indicators.cipher_b import CipherBParams, compute_cipher_b, find_divs
from tests.conftest import make_ohlcv

nan = math.nan


def _h(arr, t, k):
    return arr[t - k] if t - k >= 0 else nan


def _truthy(v):
    return not math.isnan(v) and v != 0


def ref_find_divs(src, high, low, top_limit, bot_limit, use_limits):
    """Ejecución vela a vela de f_findDivs (Pine)."""
    n = len(src)
    vw_ts, vw_th, vw_bs, vw_bl = ([nan] * n for _ in range(4))
    st_ts = st_th = st_bs = st_bl = nan  # estado de valuewhen
    res = {k: [False] * n for k in ("bear", "bull", "bear_hidden", "bull_hidden", "fractal_bot")}
    low_prev_out = [nan] * n
    for t in range(n):
        s = [_h(src, t, k) for k in range(5)]
        top = s[4] < s[2] and s[3] < s[2] and s[2] > s[1] and s[2] > s[0]
        bot = s[4] > s[2] and s[3] > s[2] and s[2] < s[1] and s[2] < s[0]
        fr = 1 if top else (-1 if bot else 0)
        f_top = s[2] if fr > 0 and (s[2] >= top_limit if use_limits else True) else nan
        f_bot = s[2] if fr < 0 and (s[2] <= bot_limit if use_limits else True) else nan
        ct, cb = _truthy(f_top), _truthy(f_bot)
        if ct:
            st_ts, st_th = s[2], _h(high, t, 2)
        if cb:
            st_bs, st_bl = s[2], _h(low, t, 2)
        vw_ts[t], vw_th[t], vw_bs[t], vw_bl[t] = st_ts, st_th, st_bs, st_bl
        high_prev, high_price = _h(vw_ts, t, 2), _h(vw_th, t, 2)
        low_prev, low_price = _h(vw_bs, t, 2), _h(vw_bl, t, 2)
        h2, l2 = _h(high, t, 2), _h(low, t, 2)
        res["bear"][t] = ct and h2 > high_price and s[2] < high_prev
        res["bull"][t] = cb and l2 < low_price and s[2] > low_prev
        res["bear_hidden"][t] = ct and h2 < high_price and s[2] > high_prev
        res["bull_hidden"][t] = cb and l2 > low_price and s[2] < low_prev
        res["fractal_bot"][t] = cb
        low_prev_out[t] = low_prev
    out = {k: np.array(v) for k, v in res.items()}
    out["low_prev"] = np.array(low_prev_out)
    return out


def ref_gold(wt2, rsi, high, low, p: CipherBParams):
    d = ref_find_divs(list(wt2), list(high), list(low), p.wt_div_ob_level, p.wt_div_os_level, True)
    n = len(wt2)
    st = nan
    vw = [nan] * n
    gold = [False] * n
    for t in range(n):
        if d["fractal_bot"][t]:
            st = _h(rsi, t, 2)
        vw[t] = st
        last_rsi = _h(vw, t, 2)
        lp = d["low_prev"][t]
        gold[t] = bool(d["bull"][t]) and lp <= p.os_level3 and wt2[t] > p.os_level3 and lp - wt2[t] <= -5 and last_rsi < 30
    return np.array(gold)


def test_find_divs_handcrafted_bullish_divergence_confirmed_two_bars_after_pivot():
    src = np.array([-50, -60, -80, -60, -50, -55, -60, -70, -60, -50], dtype=float)
    low = np.full(10, 110.0)
    low[2], low[7] = 100.0, 95.0  # precio: mínimo más bajo; oscilador: mínimo más alto
    high = low + 5
    d = find_divs(src, high, low, 45, -65, True)
    assert np.flatnonzero(d["fractal_bot"]).tolist() == [4, 9]
    assert np.flatnonzero(d["bull"]).tolist() == [9]  # confirmada en t=9, pivote en t=7
    assert not d["bull"][7]
    assert d["low_prev"][9] == -80


def test_find_divs_respects_limits():
    src = np.array([-50, -60, -80, -60, -50, -55, -60, -64, -60, -50], dtype=float)  # 2º pivote > -65
    low = np.full(10, 110.0)
    low[2], low[7] = 100.0, 95.0
    d = find_divs(src, low + 5, low, 45, -65, True)
    assert not d["bull"].any()


@pytest.mark.parametrize("seed", [1, 2, 3])
def test_vectorized_divergences_match_bar_by_bar_reference(seed):
    df = make_ohlcv(n=2500, seed=seed)
    cb = compute_cipher_b(df)
    p = CipherBParams()
    h, l = df["high"].to_numpy(), df["low"].to_numpy()
    wt2 = cb["wt2"].to_numpy()
    for top, bot, suffix in ((p.wt_div_ob_level, p.wt_div_os_level, ""), (15, -40, "_add")):
        ref = ref_find_divs(list(wt2), list(h), list(l), top, bot, True)
        np.testing.assert_array_equal(cb[f"wtBullDiv{suffix}"].to_numpy(), ref["bull"])
        np.testing.assert_array_equal(cb[f"wtBearDiv{suffix}"].to_numpy(), ref["bear"])
    np.testing.assert_array_equal(
        cb["wtGoldBuy"].to_numpy(), ref_gold(wt2, cb["rsi"].to_numpy(), h, l, p)
    )


def test_signals_are_present_on_random_data():
    counts = {k: 0 for k in ("buySignal", "sellSignal", "wtBullDiv", "wtBearDiv", "wtGoldBuy")}
    for seed in range(1, 9):
        cb = compute_cipher_b(make_ohlcv(n=4000, seed=seed))
        for k in counts:
            counts[k] += int(cb[k].sum())
    assert all(v > 0 for v in counts.values()), counts


def test_buy_sell_signal_definitions(ohlcv):
    cb = compute_cipher_b(ohlcv)
    buy = cb["buySignal"]
    assert (cb.loc[buy, "wt2"] <= -53).all()
    assert (cb.loc[buy, "wt1"] >= cb.loc[buy, "wt2"]).all()
    sell = cb["sellSignal"]
    assert (cb.loc[sell, "wt2"] >= 53).all()
    assert (cb.loc[sell, "wt1"] <= cb.loc[sell, "wt2"]).all()


def test_rsi_mfi_zero_range_modes():
    df = make_ohlcv(n=300, seed=4)
    df.iloc[150, df.columns.get_loc("high")] = df.iloc[150]["low"]
    df.iloc[150, df.columns.get_loc("open")] = df.iloc[150]["low"]
    df.iloc[150, df.columns.get_loc("close")] = df.iloc[150]["low"]
    strict = compute_cipher_b(df)
    lenient = compute_cipher_b(df, CipherBParams(mfi_zero_range="zero"))
    assert strict["rsiMFI"].iloc[150:210].isna().all()
    assert lenient["rsiMFI"].iloc[150:210].notna().all()


def test_warmup_and_nan_handling(ohlcv):
    cb = compute_cipher_b(ohlcv)
    w = cb.attrs["warmup_bars"]
    assert 0 < w < 100
    bool_cols = [c for c in cb.columns if cb[c].dtype == bool]
    assert not cb[bool_cols].iloc[:20].any().any()


def test_pivot_time_is_informative_two_bars_back(ohlcv):
    cb = compute_cipher_b(ohlcv)
    assert cb["pivot_time"].iloc[10] == ohlcv.index[8]


def test_rejects_non_positive_close():
    df = make_ohlcv(n=50)
    df.iloc[10, df.columns.get_loc("close")] = 0
    with pytest.raises(ValueError):
        compute_cipher_b(df)


def test_output_index_aligned(ohlcv):
    cb = compute_cipher_b(ohlcv)
    assert isinstance(cb, pd.DataFrame) and cb.index.equals(ohlcv.index)
