"""Garantía de cero look-ahead: añadir velas futuras nunca cambia valores pasados."""

import numpy as np
import pytest

from indicators.cipher_b import compute_cipher_b
from tests.conftest import make_ohlcv


@pytest.mark.parametrize("cut", [300, 1111, 2000, 2999])
def test_truncation_invariance_all_columns(cut):
    df = make_ohlcv(n=3000, seed=11)
    full = compute_cipher_b(df)
    part = compute_cipher_b(df.iloc[:cut])
    for col in part.columns:
        if col == "pivot_time":
            continue
        a = full[col].to_numpy()[:cut]
        b = part[col].to_numpy()
        if a.dtype == bool:
            np.testing.assert_array_equal(a, b, err_msg=col)
        else:
            np.testing.assert_allclose(a, b, rtol=0, atol=0, equal_nan=True, err_msg=col)


def test_fractal_signals_never_fire_before_two_confirming_bars():
    """Una divergencia en t debe seguir apareciendo en t al cortar exactamente en t,
    y NO puede aparecer si cortamos en t-1 (las velas t-1 y t aún no existen como confirmación)."""
    df = make_ohlcv(n=4000, seed=5)
    full = compute_cipher_b(df)
    events = np.flatnonzero(full["wtBullDiv"].to_numpy() | full["wtBearDiv"].to_numpy())
    assert len(events) > 0
    for t in events[:10]:
        upto_t = compute_cipher_b(df.iloc[: t + 1])
        assert upto_t["wtBullDiv"].iloc[-1] or upto_t["wtBearDiv"].iloc[-1]
        # El fractal en t-2 requiere las velas t-1 y t: con datos hasta t-1 no hay señal en t-2.
        upto_tm1 = compute_cipher_b(df.iloc[:t])
        assert not (upto_tm1["wtBullDiv"].iloc[t - 2] or upto_tm1["wtBearDiv"].iloc[t - 2])
