import numpy as np
import pandas as pd
import pytest


def make_ohlcv(n: int = 3000, seed: int = 7, freq: str = "1h", start_price: float = 100.0) -> pd.DataFrame:
    """Random walk OHLCV con volatilidad cambiante (genera señales de todos los tipos)."""
    rng = np.random.default_rng(seed)
    vol = 0.004 * (1 + 0.8 * np.sin(np.linspace(0, 20, n)) ** 2)
    rets = rng.normal(0, vol)
    close = start_price * np.exp(np.cumsum(rets))
    open_ = np.concatenate([[start_price], close[:-1]]) * np.exp(rng.normal(0, vol / 4))
    wick = np.abs(rng.normal(0, vol, size=(2, n)))
    high = np.maximum(open_, close) * (1 + wick[0])
    low = np.minimum(open_, close) * (1 - wick[1])
    idx = pd.date_range("2022-01-01", periods=n, freq=freq, tz="UTC")
    return pd.DataFrame(
        {"open": open_, "high": high, "low": low, "close": close, "volume": rng.uniform(1, 10, n)},
        index=idx,
    )


@pytest.fixture
def ohlcv() -> pd.DataFrame:
    return make_ohlcv()
