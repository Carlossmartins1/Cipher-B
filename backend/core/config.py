from pathlib import Path

BACKEND_DIR = Path(__file__).resolve().parent.parent
DATA_CACHE_DIR = BACKEND_DIR / "data_cache"

TIMEFRAMES: dict[str, int] = {"1h": 3600, "2h": 7200, "3h": 10800, "4h": 14400, "1d": 86400}

# Timeframes que cada proveedor sirve de forma nativa; el resto se resamplea desde 1h.
NATIVE_TIMEFRAMES: dict[str, set[str]] = {
    "ccxt": {"1h", "2h", "4h", "1d"},
    "yfinance": {"1h", "1d"},
}

CCXT_DEFAULT_START = "2017-01-01"
YF_DAILY_DEFAULT_START = "2000-01-01"
YF_INTRADAY_MAX_DAYS = 729  # Yahoo limita 1h a los últimos 730 días

MAX_GRID_COMBINATIONS = 5000
MC_MIN_SIMS, MC_MAX_SIMS = 500, 5000
MC_SAMPLE_CURVES = 150
