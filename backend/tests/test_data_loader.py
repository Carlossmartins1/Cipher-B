import numpy as np
import pandas as pd
import pytest

from services.data_loader import (
    FAILURE_TTL,
    MAX_FAILURES,
    DataError,
    DataLoader,
    drop_unclosed,
    resample_ohlcv,
    sanitize,
)


def synthetic_1h(start="2024-01-01", periods=48):
    idx = pd.date_range(start, periods=periods, freq="1h", tz="UTC")
    close = 100 + np.arange(periods, dtype=float)
    return pd.DataFrame({"open": close - 0.5, "high": close + 1, "low": close - 1, "close": close,
                         "volume": np.ones(periods)}, index=idx)


class FakeFetcher:
    """Simula un exchange con histórico fijo; registra cada llamada (since, until)."""

    def __init__(self, full: pd.DataFrame):
        self.full = full
        self.calls: list[tuple[pd.Timestamp, pd.Timestamp]] = []

    def __call__(self, rs, tf, since, until):
        self.calls.append((since, until))
        df = self.full[(self.full.index >= since) & (self.full.index < until)]
        return df.copy(), "fake"


def test_resample_3h_anchored_to_utc_and_ohlc_aggregation():
    df = synthetic_1h(periods=9)
    out, partial = resample_ohlcv(df, "3h")
    assert list(out.index.hour) == [0, 3, 6]
    first = out.iloc[0]
    assert first["open"] == df["open"].iloc[0]
    assert first["close"] == df["close"].iloc[2]
    assert first["high"] == df["high"].iloc[:3].max()
    assert first["low"] == df["low"].iloc[:3].min()
    assert first["volume"] == 3
    assert partial == 0


def test_resample_drops_still_forming_bucket():
    df = synthetic_1h(periods=10)  # 00:00..09:00 -> bucket 4h de 08:00 incompleto
    now = df.index[-1] + pd.Timedelta(hours=1)
    out, _ = resample_ohlcv(df, "4h", now=now)
    assert list(out.index.hour) == [0, 4]


def test_resample_keeps_closed_partial_session_buckets():
    df = synthetic_1h(periods=12).drop(pd.Timestamp("2024-01-01 05:00", tz="UTC"))
    out, partial = resample_ohlcv(df, "4h", now=pd.Timestamp("2024-01-02", tz="UTC"))
    assert len(out) == 3 and partial == 1


def test_drop_unclosed_bar():
    df = synthetic_1h(periods=5)
    now = df.index[-1] + pd.Timedelta(minutes=30)
    assert len(drop_unclosed(df, "1h", now)) == 4


def test_sanitize_repairs_high_low_and_drops_bad_rows():
    df = synthetic_1h(periods=4)
    df.iloc[0, df.columns.get_loc("high")] = df.iloc[0]["close"] - 5
    df.iloc[1, df.columns.get_loc("close")] = np.nan
    df.iloc[2, df.columns.get_loc("low")] = -1
    out, repaired = sanitize(df)
    assert len(out) == 2 and repaired == 1
    assert (out["high"] >= out[["open", "close"]].max(axis=1)).all()


def test_cache_written_and_incremental_update(tmp_path):
    full = synthetic_1h(periods=200)
    fetcher = FakeFetcher(full)
    clock = {"now": full.index[99] + pd.Timedelta(hours=1)}
    loader = DataLoader(cache_dir=tmp_path, fetchers={"ccxt": fetcher},
                        clock=lambda: clock["now"])
    df, cov = loader.load("BINANCE:BTCUSDT", "1h", start=full.index[0])
    assert len(df) == 100 and cov.source == "fake"
    path = tmp_path / "ccxt" / "ccxt_binance_BTC_USDT_1h.parquet"
    assert path.exists()

    # Sin velas nuevas cerradas: no se llama a la red
    n_calls = len(fetcher.calls)
    loader.load("BINANCE:BTCUSDT", "1h", start=full.index[0])
    assert len(fetcher.calls) == n_calls

    # Avanza el reloj 50 velas: solo se pide desde last - 2 velas
    clock["now"] = full.index[149] + pd.Timedelta(hours=1)
    df2, _ = loader.load("BINANCE:BTCUSDT", "1h", start=full.index[0])
    since, _ = fetcher.calls[-1]
    assert since == full.index[97]
    assert len(df2) == 150 and df2.index.is_monotonic_increasing and not df2.index.duplicated().any()
    pd.testing.assert_frame_equal(df2, full.iloc[:150], check_freq=False, check_names=False)


def test_three_hour_is_resampled_from_cached_1h(tmp_path):
    full = synthetic_1h(periods=48)
    loader = DataLoader(cache_dir=tmp_path, fetchers={"ccxt": FakeFetcher(full)},
                        clock=lambda: full.index[-1] + pd.Timedelta(hours=1))
    df, cov = loader.load("BTC/USDT", "3h", start=full.index[0])
    assert cov.resampled and cov.native_timeframe == "1h" and len(df) == 16
    assert (tmp_path / "ccxt" / "ccxt_binance_BTC_USDT_1h.parquet").exists()


def test_yfinance_intraday_warns_about_history_limit(tmp_path):
    full = synthetic_1h(periods=48)
    loader = DataLoader(cache_dir=tmp_path, fetchers={"yfinance": FakeFetcher(full)},
                        clock=lambda: full.index[-1] + pd.Timedelta(hours=1))
    df, cov = loader.load("FX:EURUSD", "4h", start=full.index[0])
    assert cov.resampled and any("730" in w for w in cov.warnings)


def test_date_range_filter(tmp_path):
    full = synthetic_1h(periods=48)
    loader = DataLoader(cache_dir=tmp_path, fetchers={"ccxt": FakeFetcher(full)},
                        clock=lambda: full.index[-1] + pd.Timedelta(hours=1))
    df, _ = loader.load("BTC/USDT", "1h", start=full.index[10], end=full.index[20])
    assert df.index[0] == full.index[10] and df.index[-1] == full.index[20]


class FallbackFetcher(FakeFetcher):
    """Binance no lista el par: responde siempre el exchange de respaldo."""

    def __call__(self, rs, tf, since, until):
        self.calls.append((since, until))
        self.exchanges = getattr(self, "exchanges", []) + [(rs.exchange_id, rs.fallback_exchange_id)]
        df = self.full[(self.full.index >= since) & (self.full.index < until)]
        return df.copy(), f"ccxt:{rs.fallback_exchange_id or rs.exchange_id}"


def test_fallback_exchange_data_cached_under_its_own_name(tmp_path):
    full = synthetic_1h(periods=200)
    fetcher = FallbackFetcher(full)
    clock = {"now": full.index[99] + pd.Timedelta(hours=1)}
    loader = DataLoader(cache_dir=tmp_path, fetchers={"ccxt": fetcher}, clock=lambda: clock["now"])
    _, cov = loader.load("OKX:SOLUSDT", "1h", start=full.index[0])
    assert cov.source == "ccxt:okx"
    assert (tmp_path / "ccxt" / "ccxt_okx_SOL_USDT_1h.parquet").exists()
    assert not (tmp_path / "ccxt" / "ccxt_binance_SOL_USDT_1h.parquet").exists()

    # La actualización reutiliza la caché de OKX y pide velas solo a OKX
    clock["now"] = full.index[149] + pd.Timedelta(hours=1)
    df, _ = loader.load("OKX:SOLUSDT", "1h", start=full.index[0])
    assert len(df) == 150 and fetcher.exchanges[-1] == ("okx", None)


def test_failed_download_is_remembered_for_a_while(tmp_path):
    calls = []

    def failing(rs, tf, since, until):
        calls.append(rs.provider_symbol)
        raise DataError(f"{rs.provider_symbol} no existe en binance")

    clock = {"now": pd.Timestamp("2024-06-01", tz="UTC")}
    loader = DataLoader(cache_dir=tmp_path, fetchers={"ccxt": failing}, clock=lambda: clock["now"])
    for _ in range(3):
        with pytest.raises(DataError, match="no existe"):
            loader.load("BINANCE:FAKECOINUSDT", "1h")
    assert len(calls) == 1

    clock["now"] += FAILURE_TTL
    with pytest.raises(DataError):
        loader.load("BINANCE:FAKECOINUSDT", "1h")
    assert len(calls) == 2


def test_empty_download_is_remembered(tmp_path):
    fetcher = FakeFetcher(synthetic_1h(periods=0))
    loader = DataLoader(cache_dir=tmp_path, fetchers={"yfinance": fetcher},
                        clock=lambda: pd.Timestamp("2024-06-01", tz="UTC"))
    for _ in range(2):
        with pytest.raises(DataError, match="Sin datos"):
            loader.load("NASDAQ:NOEXISTE", "1d")
    assert len(fetcher.calls) == 1


def test_failure_memory_is_bounded(tmp_path):
    loader = DataLoader(cache_dir=tmp_path, fetchers={})
    now = pd.Timestamp("2024-06-01", tz="UTC")
    for i in range(MAX_FAILURES + 50):
        loader._remember_failure(f"k{i}", now, "x")
    assert len(loader._failures) == MAX_FAILURES and loader._recent_failure("k0", now) is None


@pytest.mark.network
@pytest.mark.parametrize("ticker,tf", [("BINANCE:BTCUSDT", "4h"), ("FX:EURUSD", "1h"), ("ICEUS:CC1!", "1d")])
def test_real_download(tmp_path, ticker, tf):
    df, cov = DataLoader(cache_dir=tmp_path).load(ticker, tf, start="2025-01-01")
    assert len(df) > 50 and cov.bars == len(df)
