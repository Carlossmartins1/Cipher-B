import time

import pandas as pd
import pytest
from fastapi.testclient import TestClient

import services.data_loader as dl
from app.main import app
from tests.conftest import make_ohlcv

FRAMES = {
    "1h": make_ohlcv(n=6000, seed=31, freq="1h"),
    "2h": make_ohlcv(n=3000, seed=32, freq="2h"),
    "4h": make_ohlcv(n=2000, seed=33, freq="4h"),
    "1d": make_ohlcv(n=800, seed=34, freq="1D"),
}
NOW = pd.Timestamp("2022-09-10", tz="UTC")


def fake_fetch(rs, tf, since, until):
    df = FRAMES[tf]
    return df[(df.index >= since) & (df.index < until)].copy(), "fake"


@pytest.fixture
def client(tmp_path, monkeypatch):
    loader = dl.DataLoader(cache_dir=tmp_path, fetchers={"ccxt": fake_fetch, "yfinance": fake_fetch},
                           clock=lambda: NOW)
    monkeypatch.setattr(dl, "_default_loader", loader)
    return TestClient(app)


def test_health_and_assets(client):
    assert client.get("/api/health").json() == {"status": "ok"}
    data = client.get("/api/assets").json()
    symbols = {f["resolved"]["provider_symbol"] for f in data["favorites"]}
    assert {"BTC/USDT", "ETH/USDT", "SOL/USDT", "LINK/USDT", "EURUSD=X", "GC=F", "CC=F", "CL=F"} <= symbols
    assert data["timeframes"] == ["1h", "2h", "3h", "4h", "1d"]


def test_resolve_endpoint(client):
    r = client.get("/api/symbols/resolve", params={"ticker": "ICEUS:CC1!"})
    assert r.status_code == 200 and r.json()["provider_symbol"] == "CC=F"
    bad = client.get("/api/symbols/resolve", params={"ticker": "FOO:BAR"})
    assert bad.status_code == 422 and bad.json()["suggestions"]


def test_backtest_with_montecarlo(client):
    body = {
        "ticker": "BINANCE:BTCUSDT", "timeframe": "4h", "start": "2022-01-15",
        "strategy": {"direction": "both", "long_triggers": ["buySignal", "wtBullDiv"],
                     "short_triggers": ["sellSignal"]},
        "montecarlo": {"n_sims": 500, "method": "bootstrap"},
    }
    r = client.post("/api/backtest", json=body)
    assert r.status_code == 200, r.text
    out = r.json()
    assert set(out["metrics"]) == {"full", "in_sample", "out_of_sample"}
    assert out["coverage"]["first"] >= "2022-01-15"
    assert out["costs_used"]["commission_pct"] == 0.04  # defaults de cripto
    assert out["trades"] and out["montecarlo"]["available"]
    assert len(out["montecarlo"]["sample_curves"]) == 150
    mc = out["montecarlo"]
    assert mc["final_equity"]["p5"] <= mc["final_equity"]["p50"] <= mc["final_equity"]["p95"]
    assert {t["segment"] for t in out["trades"]} <= {"in_sample", "out_of_sample"}


def test_backtest_three_hour_resampled_and_custom_costs(client):
    body = {"ticker": "BTC/USDT", "timeframe": "3h", "costs": {"commission_pct": 0.1, "slippage_pct": 0,
                                                              "swap_long_daily_pct": 0, "swap_short_daily_pct": 0},
            "montecarlo": {"enabled": False}}
    out = client.post("/api/backtest", json=body).json()
    assert out["coverage"]["resampled"] and out["coverage"]["native_timeframe"] == "1h"
    assert out["costs_used"]["commission_pct"] == 0.1
    assert out["montecarlo"]["available"] is False


def test_backtest_validation_errors(client):
    assert client.post("/api/backtest", json={"ticker": "BTC/USDT", "timeframe": "5m"}).status_code == 422
    assert client.post("/api/backtest", json={"ticker": "BTC/USDT", "montecarlo": {"n_sims": 10}}).status_code == 422
    assert client.post("/api/backtest", json={"ticker": "NOPE:XYZ"}).status_code == 422


def test_signals_endpoint(client):
    out = client.get("/api/signals", params={"ticker": "BINANCE:ETHUSDT", "tf": "1h"}).json()
    assert out["events"]
    div = [e for e in out["events"] if e["signal"] == "wtBullDiv"]
    assert div and all(e["pivot_time"] < e["time"] for e in div)


def test_optimize_job_lifecycle(client):
    body = {"base": {"ticker": "BINANCE:BTCUSDT", "timeframe": "4h",
                     "strategy": {"direction": "both"}},
            "grid": {"timeframes": ["2h", "4h"], "atr_sl_mult": [1, 2], "rr_ratio": [1.5, 3]},
            "min_trades": 3}
    r = client.post("/api/optimize", json=body)
    assert r.status_code == 202
    job_id = r.json()["job_id"]
    for _ in range(200):
        job = client.get(f"/api/optimize/{job_id}").json()
        if job["status"] in ("done", "error"):
            break
        time.sleep(0.05)
    assert job["status"] == "done", job
    res = job["result"]
    assert res["evaluated"] == 8 and len(res["rows"]) == 8
    assert set(res["coverage"]) == {"2h", "4h"}
    assert client.get("/api/optimize/doesnotexist").status_code == 404


def test_openapi_schema_builds(client):
    spec = client.get("/openapi.json").json()
    assert "/api/backtest" in spec["paths"] and "BacktestResponse" in spec["components"]["schemas"]
