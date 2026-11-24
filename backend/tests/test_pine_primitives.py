import numpy as np
import pytest

from indicators import pine

nan = np.nan


def test_shift_is_pine_history_operator():
    x = np.array([1.0, 2.0, 3.0])
    np.testing.assert_array_equal(pine.shift(x, 1), [nan, 1.0, 2.0])
    np.testing.assert_array_equal(pine.shift(np.array([True, False]), 1), [False, True])


def test_truthy_matches_pine_float_to_bool():
    np.testing.assert_array_equal(pine.truthy(np.array([nan, 0.0, -3.0, 2.0])), [False, False, True, True])


def test_sma_needs_full_window():
    np.testing.assert_allclose(pine.sma(np.array([1, 2, 3, 4.0]), 3), [nan, nan, 2.0, 3.0])
    assert np.isnan(pine.sma(np.array([1, nan, 3, 4.0]), 3)[3])


def test_ema_seeded_with_sma():
    x = np.array([1.0, 2.0, 3.0, 4.0, 5.0])
    out = pine.ema(x, 3)
    a = 0.5
    assert np.isnan(out[0]) and np.isnan(out[1])
    assert out[2] == pytest.approx(2.0)
    assert out[3] == pytest.approx(a * 4 + (1 - a) * 2.0)
    assert out[4] == pytest.approx(a * 5 + (1 - a) * out[3])


def test_ema_skips_leading_nans():
    x = np.array([nan, nan, 2.0, 4.0, 6.0, 8.0])
    out = pine.ema(x, 2)
    assert np.isnan(out[:3]).all()
    assert out[3] == pytest.approx(3.0)
    assert out[4] == pytest.approx((2 / 3) * 6 + (1 / 3) * 3.0)


def test_rma_alpha():
    out = pine.rma(np.array([2.0, 4.0, 6.0, 8.0]), 2)
    assert out[1] == pytest.approx(3.0)
    assert out[2] == pytest.approx(0.5 * 6 + 0.5 * 3.0)


def test_rsi_hand_computed_and_edge_cases():
    x = np.array([1.0, 2.0, 1.0, 2.0, 3.0])
    out = pine.rsi(x, 2)
    # bar2: up=rma([1,0])=0.5, down=0.5 -> 50
    assert out[2] == pytest.approx(50.0)
    # bar3: up=0.5*1+0.5*0.5=0.75, down=0.25 -> 100-100/(1+3)=75
    assert out[3] == pytest.approx(75.0)
    assert pine.rsi(np.arange(1.0, 10.0), 3)[-1] == 100.0  # down == 0
    assert pine.rsi(np.arange(10.0, 1.0, -1), 3)[-1] == 0.0  # up == 0


def test_stoch_zero_range_is_na():
    x = np.array([5.0, 5.0, 5.0, 6.0])
    out = pine.stoch(x, x, x, 3)
    assert np.isnan(out[2])
    assert out[3] == pytest.approx(100.0)


def test_cross_both_directions():
    a = np.array([0.0, 2.0, 2.0, 0.0])
    b = np.array([1.0, 1.0, 1.0, 1.0])
    np.testing.assert_array_equal(pine.cross(a, b), [False, True, False, True])


def test_valuewhen_keeps_last_value_and_na_at_occurrence():
    cond = np.array([False, True, False, True, False])
    src = np.array([10.0, 11.0, 12.0, nan, 14.0])
    np.testing.assert_array_equal(pine.valuewhen(cond, src), [nan, 11.0, 11.0, nan, nan])


def test_safe_div_by_zero_is_na():
    np.testing.assert_array_equal(pine.safe_div(np.array([1.0, 1.0]), np.array([0.0, 2.0])), [nan, 0.5])


def test_atr_first_bar_uses_high_low():
    tr = pine.true_range(np.array([10.0, 12.0]), np.array([8.0, 11.0]), np.array([9.0, 11.5]))
    np.testing.assert_allclose(tr, [2.0, 3.0])
