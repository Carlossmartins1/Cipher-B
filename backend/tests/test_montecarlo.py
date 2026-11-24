import numpy as np
import pytest

from services.montecarlo import MonteCarloConfig, run_montecarlo

RNG = np.random.default_rng(3)
RETURNS = np.concatenate([np.full(40, 0.02), np.full(60, -0.01)])
RNG.shuffle(RETURNS)


def test_permutation_preserves_final_capital_but_varies_drawdown():
    res = run_montecarlo(RETURNS, 10_000, MonteCarloConfig(n_sims=500, method="permutation"))
    expected = 10_000 * np.prod(1 + RETURNS)
    assert res["final_equity_invariant"]
    assert res["final_equity"]["p5"] == pytest.approx(expected)
    assert res["final_equity"]["p95"] == pytest.approx(expected)
    assert res["max_drawdown_pct"]["p95"] > res["max_drawdown_pct"]["p5"]


def test_bootstrap_varies_final_capital_and_percentiles_are_ordered():
    res = run_montecarlo(RETURNS, 10_000, MonteCarloConfig(n_sims=1000, method="bootstrap"))
    fe = res["final_equity"]
    assert fe["p5"] < fe["p25"] <= fe["p50"] <= fe["p75"] < fe["p95"]
    dd = res["max_drawdown_pct"]
    assert dd["p5"] <= dd["p50"] <= dd["p95"]
    bands = res["bands"]
    assert all(a <= b for a, b in zip(bands["p5"], bands["p95"]))


def test_real_curve_matches_compounded_trades():
    res = run_montecarlo(RETURNS, 10_000, MonteCarloConfig(n_sims=500, max_points=10_000))
    assert res["real_curve"][-1] == pytest.approx(10_000 * np.prod(1 + RETURNS))
    assert len(res["real_curve"]) == len(RETURNS) + 1


def test_ruin_zero_without_losses_and_certain_with_only_losses():
    assert run_montecarlo(np.full(20, 0.01), 1000, MonteCarloConfig(n_sims=500))["probability_of_ruin_pct"] == 0
    res = run_montecarlo(np.full(50, -0.02), 1000, MonteCarloConfig(n_sims=500, ruin_threshold_pct=30))
    assert res["probability_of_ruin_pct"] == 100


def test_ruin_is_path_based_not_only_final():
    # Orden [-40%, +100%] toca la ruina y acaba en 1200; orden [+100%, -40%] nunca baja de 1000.
    r = np.array([-0.4, 1.0])
    res = run_montecarlo(r, 1000, MonteCarloConfig(n_sims=1000, method="permutation"))
    assert res["final_equity"]["p5"] == pytest.approx(1200)  # ninguna acaba en pérdidas
    assert 40 < res["probability_of_ruin_pct"] < 60


def test_sample_and_downsampling_sizes():
    r = np.random.default_rng(1).normal(0.001, 0.01, 2000)
    res = run_montecarlo(r, 1000, MonteCarloConfig(n_sims=800, sample_curves=150, max_points=300))
    assert len(res["sample_curves"]) == 150
    assert len(res["x"]) <= 300 and res["x"][0] == 0 and res["x"][-1] == 2000
    assert all(len(c) == len(res["x"]) for c in res["sample_curves"])


def test_seed_reproducible_and_validation():
    a = run_montecarlo(RETURNS, 1000, MonteCarloConfig(n_sims=500, seed=9))
    b = run_montecarlo(RETURNS, 1000, MonteCarloConfig(n_sims=500, seed=9))
    assert a["final_equity"] == b["final_equity"]
    with pytest.raises(ValueError):
        run_montecarlo(RETURNS, 1000, MonteCarloConfig(n_sims=100))
    assert run_montecarlo([], 1000)["available"] is False


def test_skip_prob_breaks_permutation_invariance():
    res = run_montecarlo(RETURNS, 10_000, MonteCarloConfig(n_sims=500, method="permutation", skip_prob=0.2))
    assert not res["final_equity_invariant"]
    assert res["final_equity"]["p5"] < res["final_equity"]["p95"]
