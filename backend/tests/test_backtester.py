import numpy as np
import pandas as pd
import pytest

from services.backtester import (
    BacktestConfig,
    CostConfig,
    ExitConfig,
    PreparedData,
    RiskConfig,
    prepare,
    run_backtest,
    simulate,
)
from services.strategy import FilterConfig, StrategyConfig
from tests.conftest import make_ohlcv

N = 60


def flat_market(n=N, price=100.0):
    idx = pd.date_range("2024-01-01", periods=n, freq="1h", tz="UTC")
    p = np.full(n, price)
    return pd.DataFrame({"open": p, "high": p + 0.5, "low": p - 0.5, "close": p, "volume": 1.0}, index=idx)


def make_data(df, buy_at=(), sell_at=(), atr_value=2.0):
    n = len(df)
    cb = pd.DataFrame(index=df.index)
    for col in ("buySignal", "sellSignal", "wtGoldBuy", "wtBullDiv", "wtBearDiv", "wtBullDiv_add",
                "wtBearDiv_add", "buySignalDiv", "sellSignalDiv"):
        cb[col] = False
    cb.iloc[list(buy_at), cb.columns.get_loc("buySignal")] = True
    cb.iloc[list(sell_at), cb.columns.get_loc("sellSignal")] = True
    cb["rsi"], cb["stochK"], cb["rsiMFI"] = 50.0, 50.0, 1.0
    return PreparedData(df=df, cb=cb, atr={14: np.full(n, atr_value)}, trade_start=0,
                        bars_per_year=8760.0, tf_seconds=3600)


def no_cost_cfg(**exit_kw):
    return BacktestConfig(
        strategy=StrategyConfig(direction="both"),
        exits=ExitConfig(**{"atr_sl_mult": 1.5, "rr_ratio": 2.0, **exit_kw}),
        costs=CostConfig(0, 0, 0, 0),
        risk=RiskConfig(initial_capital=10_000, risk_pct=1.0, max_leverage=100),
    )


def set_bar(df, i, **kw):
    for k, v in kw.items():
        df.iloc[i, df.columns.get_loc(k)] = v


def test_entry_at_next_open_and_take_profit():
    df = flat_market()
    set_bar(df, 6, open=100.0)
    set_bar(df, 9, high=107.0)
    res = simulate(make_data(df, buy_at=[5]), no_cost_cfg(), 0, N)
    (tr,) = res["trades"]
    assert tr["signal_time"] == df.index[5].isoformat()
    assert tr["entry_time"] == df.index[6].isoformat()
    assert tr["entry_price"] == 100.0
    assert tr["stop_loss"] == pytest.approx(97.0) and tr["take_profit"] == pytest.approx(106.0)
    assert tr["exit_reason"] == "take_profit" and tr["exit_price"] == pytest.approx(106.0)
    assert tr["r_multiple"] == pytest.approx(2.0)
    assert tr["pnl"] == pytest.approx(200.0)


def test_same_bar_sl_and_tp_assumes_stop_loss():
    df = flat_market()
    set_bar(df, 8, high=110.0, low=90.0)
    (tr,) = simulate(make_data(df, buy_at=[5]), no_cost_cfg(), 0, N)["trades"]
    assert tr["exit_reason"] == "stop_loss" and tr["exit_price"] == pytest.approx(97.0)
    assert tr["r_multiple"] == pytest.approx(-1.0)


def test_gap_through_stop_fills_at_open():
    df = flat_market()
    set_bar(df, 8, open=95.0, high=95.5, low=94.0, close=95.0)
    (tr,) = simulate(make_data(df, buy_at=[5]), no_cost_cfg(), 0, N)["trades"]
    assert tr["exit_reason"] == "stop_loss" and tr["exit_price"] == pytest.approx(95.0)
    assert tr["r_multiple"] < -1.0


def test_short_trade_mirror():
    df = flat_market()
    set_bar(df, 9, low=93.0)
    (tr,) = simulate(make_data(df, sell_at=[5]), no_cost_cfg(), 0, N)["trades"]
    assert tr["direction"] == "short" and tr["exit_reason"] == "take_profit"
    assert tr["exit_price"] == pytest.approx(94.0) and tr["pnl"] == pytest.approx(200.0)


def test_commission_and_slippage_math():
    df = flat_market()
    set_bar(df, 9, high=120.0)
    cfg = no_cost_cfg()
    cfg.costs = CostConfig(commission_pct=0.1, slippage_pct=0.05, swap_long_daily_pct=0, swap_short_daily_pct=0)
    (tr,) = simulate(make_data(df, buy_at=[5]), cfg, 0, N)["trades"]
    entry = 100 * 1.0005
    tp = entry + 2 * 3.0
    exit_px = tp * (1 - 0.0005)
    size = 100 / (3.0 + entry * (2 * 0.001 + 0.0005))
    assert tr["entry_price"] == pytest.approx(entry)
    assert tr["exit_price"] == pytest.approx(exit_px)
    assert tr["size"] == pytest.approx(size)
    assert tr["fees"] == pytest.approx(0.001 * size * (entry + exit_px))
    assert tr["pnl"] == pytest.approx(size * (exit_px - entry) - tr["fees"])
    assert tr["slippage_cost"] == pytest.approx(size * (100 * 0.0005 + tp * 0.0005))


@pytest.mark.parametrize("exit_bar,expected_days", [(20, 0), (32, 1), (60 - 1, 2)])
def test_funding_only_after_24h(exit_bar, expected_days):
    n = 80
    df = flat_market(n)
    set_bar(df, exit_bar, high=110.0)
    cfg = no_cost_cfg()
    cfg.costs = CostConfig(0, 0, swap_long_daily_pct=0.1, swap_short_daily_pct=0.1)
    (tr,) = simulate(make_data(df, buy_at=[5]), cfg, 0, n)["trades"]
    assert int(tr["days_held"]) == expected_days or (expected_days == 0 and tr["days_held"] <= 1)
    assert tr["funding"] == pytest.approx(tr["notional"] * 0.001 * expected_days)


def test_opposite_signal_exit_at_next_open_and_reversal():
    df = flat_market()
    set_bar(df, 13, open=101.0)
    cfg = no_cost_cfg(exit_on_opposite=True, use_take_profit=False)
    trades = simulate(make_data(df, buy_at=[5], sell_at=[12]), cfg, 0, N)["trades"]
    assert trades[0]["exit_reason"] == "signal"
    assert trades[0]["exit_time"] == df.index[13].isoformat()
    assert trades[0]["exit_price"] == pytest.approx(101.0)
    # El mismo sellSignal abre el corto en el mismo open
    assert trades[1]["direction"] == "short" and trades[1]["entry_time"] == df.index[13].isoformat()


def test_end_of_data_forced_close_and_signals_ignored_while_in_position():
    df = flat_market()
    trades = simulate(make_data(df, buy_at=[5, 7, 9]), no_cost_cfg(), 0, N)["trades"]
    assert len(trades) == 1 and trades[0]["exit_reason"] == "end_of_data"


def test_signal_on_last_bar_is_not_traded():
    df = flat_market()
    assert simulate(make_data(df, buy_at=[N - 1]), no_cost_cfg(), 0, N)["trades"] == []


def test_equity_curve_matches_trades():
    df = flat_market()
    set_bar(df, 9, high=107.0)
    res = simulate(make_data(df, buy_at=[5]), no_cost_cfg(), 0, N)
    assert res["equity"].iloc[-1] == pytest.approx(10_200.0)
    assert res["metrics"]["final_equity"] == pytest.approx(10_200.0)
    assert res["metrics"]["win_rate"] == 1.0


def test_real_indicator_pipeline_entries_always_next_bar(ohlcv):
    data = prepare(ohlcv)
    cfg = BacktestConfig(strategy=StrategyConfig(direction="both", long_triggers=["buySignal", "wtBullDiv"],
                                                 short_triggers=["sellSignal"]))
    res = run_backtest(data, cfg)
    trades = res["full"]["trades"]
    assert len(trades) > 5
    idx = {t.isoformat(): i for i, t in enumerate(ohlcv.index)}
    for tr in trades:
        assert idx[tr["entry_time"]] == idx[tr["signal_time"]] + 1
        assert tr["entry_price"] == pytest.approx(ohlcv["open"].iloc[idx[tr["entry_time"]]] * (1 + (0.0002 if tr["direction"] == "long" else -0.0002)))
    m = res["full"]["metrics"]
    assert m["trades"] == len(trades)
    assert res["in_sample"]["metrics"]["trades"] + res["out_of_sample"]["metrics"]["trades"] >= len(trades) - 1


def test_backtest_has_no_lookahead_by_truncation():
    df = make_ohlcv(n=3000, seed=21)
    cfg = BacktestConfig(strategy=StrategyConfig(direction="both", long_triggers=["buySignal"],
                                                 short_triggers=["sellSignal"]))
    full = simulate(prepare(df), cfg, prepare(df).trade_start, len(df))["trades"]
    cut = 2000
    part_data = prepare(df.iloc[:cut])
    part = simulate(part_data, cfg, part_data.trade_start, cut)["trades"]
    closed_before_cut = [t for t in full if pd.Timestamp(t["exit_time"]) < df.index[cut - 1]]
    assert closed_before_cut and part[: len(closed_before_cut)] == closed_before_cut


def test_filters_reduce_entries(ohlcv):
    data = prepare(ohlcv)
    base = BacktestConfig(strategy=StrategyConfig(direction="long", long_triggers=["buySignal"]))
    filt = BacktestConfig(strategy=StrategyConfig(direction="long", long_triggers=["buySignal"],
                                                  filters=FilterConfig(trend_filter=True, rsi_max=35)))
    n_base = len(simulate(data, base, data.trade_start, len(ohlcv))["trades"])
    n_filt = len(simulate(data, filt, data.trade_start, len(ohlcv))["trades"])
    assert n_filt <= n_base
