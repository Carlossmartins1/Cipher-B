import pytest

from services.backtester import BacktestConfig, prepare
from services.optimizer import GridSpec, OptimizeSettings, count_combinations, run_grid, windows
from services.strategy import StrategyConfig
from tests.conftest import make_ohlcv


@pytest.fixture(scope="module")
def datasets():
    return {"1h": prepare(make_ohlcv(n=3000, seed=8)), "4h": prepare(make_ohlcv(n=1500, seed=9, freq="4h"))}


def base_cfg():
    return BacktestConfig(strategy=StrategyConfig(direction="both"))


SPEC = GridSpec(timeframes=["1h", "4h"], long_trigger_sets=[["buySignal"], ["buySignal", "wtBullDiv"]],
                atr_sl_mult=[1.0, 2.0], rr_ratio=[1.5, 3.0])


def test_holdout_grid_rows_ranked_and_complete(datasets):
    progress = []
    out = run_grid(datasets, base_cfg(), SPEC, OptimizeSettings(min_trades=3),
                   progress=lambda d, t: progress.append((d, t)))
    assert out["total_combinations"] == count_combinations(SPEC) == 16
    assert out["evaluated"] == 16 and progress[-1] == (16, 16)
    rows = out["rows"]
    assert [r["rank"] for r in rows] == list(range(1, 17))
    valid_scores = [r["is_score"] for r in rows if r["valid"]]
    assert valid_scores == sorted(valid_scores, reverse=True)
    assert len({r["id"] for r in rows}) == 16
    for r in rows:
        assert set(r["in_sample"]) >= {"trades", "profit_factor", "sharpe"}
        assert r["timeframe"] in ("1h", "4h")


def test_rolling_windows_and_walk_forward_summary(datasets):
    data = datasets["1h"]
    w = windows(data, OptimizeSettings(wf_mode="rolling", n_windows=3))
    assert len(w) == 3 and w[0][0] == data.trade_start and w[-1][2] == len(data.df)
    assert all(a < cut < b for a, cut, b in w)
    out = run_grid({"1h": data}, base_cfg(), GridSpec(timeframes=["1h"], atr_sl_mult=[1.0, 2.0]),
                   OptimizeSettings(wf_mode="rolling", n_windows=3, min_trades=3))
    assert len(out["walk_forward"]["windows"]) == 3


def test_grid_limit_enforced(datasets):
    huge = GridSpec(atr_sl_mult=list(range(100)), rr_ratio=list(range(100)))
    with pytest.raises(ValueError):
        run_grid(datasets, base_cfg(), huge, OptimizeSettings())


def test_parallel_matches_sequential(datasets):
    spec = GridSpec(timeframes=["1h"], atr_sl_mult=[1.0, 1.5, 2.0, 2.5], rr_ratio=[1.0, 1.5, 2.0, 2.5],
                    exit_on_opposite=[False, True], trend_filter=[False, True])  # 64 combos > 50 -> procesos
    par = run_grid({"1h": datasets["1h"]}, base_cfg(), spec, OptimizeSettings(min_trades=3, max_workers=2))
    seq = run_grid({"1h": datasets["1h"]}, base_cfg(), spec, OptimizeSettings(min_trades=3, max_workers=1))
    key = lambda rows: sorted((r["id"], r["in_sample"]["trades"], r["out_of_sample"]["trades"]) for r in rows)
    assert key(par["rows"]) == key(seq["rows"])
