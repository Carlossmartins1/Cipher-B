import pytest

from services.ticker_normalizer import TickerError, resolve

CASES = [
    # (entrada, proveedor, símbolo proveedor, clase, market_type)
    ("BINANCE:BTCUSDT", "ccxt", "BTC/USDT", "crypto", "spot"),
    ("binance:ethusdt", "ccxt", "ETH/USDT", "crypto", "spot"),
    ("BYBIT:LINKUSDT", "ccxt", "LINK/USDT", "crypto", "spot"),
    ("BYBIT:LINKUSDT.P", "ccxt", "LINK/USDT:USDT", "crypto", "swap"),
    ("BINANCE:SOLUSDT.P", "ccxt", "SOL/USDT:USDT", "crypto", "swap"),
    ("BINANCE:BTCFDUSD", "ccxt", "BTC/FDUSD", "crypto", "spot"),
    ("BINANCE:ETHBTC", "ccxt", "ETH/BTC", "crypto", "spot"),
    ("COINBASE:BTCUSD", "ccxt", "BTC/USDT", "crypto", "spot"),
    ("CRYPTO:BTCUSD", "ccxt", "BTC/USDT", "crypto", "spot"),
    ("OKX:SOLUSDC", "ccxt", "SOL/USDC", "crypto", "spot"),
    ("BTC/USDT", "ccxt", "BTC/USDT", "crypto", "spot"),
    ("BTC/USDT:USDT", "ccxt", "BTC/USDT:USDT", "crypto", "swap"),
    ("BTCUSDT", "ccxt", "BTC/USDT", "crypto", "spot"),
    ("FX:EURUSD", "yfinance", "EURUSD=X", "forex", "spot"),
    ("FX_IDC:USDJPY", "yfinance", "USDJPY=X", "forex", "spot"),
    ("OANDA:GBPUSD", "yfinance", "GBPUSD=X", "forex", "spot"),
    ("PEPPERSTONE:AUDNZD", "yfinance", "AUDNZD=X", "forex", "spot"),
    ("EURUSD", "yfinance", "EURUSD=X", "forex", "spot"),
    ("OANDA:XAUUSD", "yfinance", "GC=F", "metal", "cfd_proxy"),
    ("XAUUSD", "yfinance", "GC=F", "metal", "cfd_proxy"),
    ("FOREXCOM:XAGUSD", "yfinance", "SI=F", "metal", "cfd_proxy"),
    ("TVC:GOLD", "yfinance", "GC=F", "metal", "cfd_proxy"),
    ("TVC:USOIL", "yfinance", "CL=F", "energy", "cfd_proxy"),
    ("TVC:UKOIL", "yfinance", "BZ=F", "energy", "cfd_proxy"),
    ("TVC:DXY", "yfinance", "DX-Y.NYB", "index", "index"),
    ("TVC:SPX", "yfinance", "^GSPC", "index", "index"),
    ("TVC:US10Y", "yfinance", "^TNX", "rates", "index"),
    ("ICEUS:CC1!", "yfinance", "CC=F", "agri", "future"),
    ("ICEUS:KC1!", "yfinance", "KC=F", "agri", "future"),
    ("NYMEX:CL1!", "yfinance", "CL=F", "energy", "future"),
    ("COMEX:GC1!", "yfinance", "GC=F", "metal", "future"),
    ("CME_MINI:ES1!", "yfinance", "ES=F", "index", "future"),
    ("CBOT:ZC1!", "yfinance", "ZC=F", "agri", "future"),
    ("CME:6E1!", "yfinance", "6E=F", "forex", "future"),
    ("ICEEUR:BRN1!", "yfinance", "BZ=F", "energy", "future"),
    ("CC1!", "yfinance", "CC=F", "agri", "future"),
    ("NASDAQ:AAPL", "yfinance", "AAPL", "equity", "spot"),
    ("NYSE:BRK.B", "yfinance", "BRK-B", "equity", "spot"),
    ("BME:SAN", "yfinance", "SAN.MC", "equity", "spot"),
    ("XETR:SAP", "yfinance", "SAP.DE", "equity", "spot"),
    ("EURUSD=X", "yfinance", "EURUSD=X", "forex", "spot"),
    ("GC=F", "yfinance", "GC=F", "metal", "future"),
    ("CC=F", "yfinance", "CC=F", "agri", "future"),
    ("^GSPC", "yfinance", "^GSPC", "index", "index"),
    ("https://www.tradingview.com/symbols/BINANCE-BTCUSDT/", "ccxt", "BTC/USDT", "crypto", "spot"),
    ("https://es.tradingview.com/chart/abc/?symbol=OANDA%3AXAUUSD", "yfinance", "GC=F", "metal", "cfd_proxy"),
    ("  icEUs:cc1!  ", "yfinance", "CC=F", "agri", "future"),
]


@pytest.mark.parametrize("raw,provider,symbol,cls,mtype", CASES)
def test_resolve_table(raw, provider, symbol, cls, mtype):
    r = resolve(raw)
    assert (r.provider, r.provider_symbol, r.asset_class, r.market_type) == (provider, symbol, cls, mtype)
    assert r.cost_defaults["commission_pct"] >= 0


def test_crypto_uses_binance_with_fallback_to_original_exchange():
    r = resolve("BYBIT:LINKUSDT")
    assert r.exchange_id == "binance"
    assert r.fallback_exchange_id == "bybit"
    assert resolve("BINANCE:BTCUSDT").fallback_exchange_id is None


def test_proxies_are_flagged():
    assert resolve("OANDA:XAUUSD").is_proxy
    assert resolve("COINBASE:BTCUSD").is_proxy
    assert resolve("NYMEX:CL2!").is_proxy
    assert not resolve("FX:EURUSD").is_proxy


def test_cache_key_is_filesystem_safe():
    key = resolve("BINANCE:BTCUSDT.P").cache_key
    assert "/" not in key and ":" not in key


@pytest.mark.parametrize("raw", ["", "   ", "FOO:BAR", "OANDA:NOTAPAIR", "TVC:NOPE", "OANDA:XAUEUR",
                                 "BINANCE:XYZ"])
def test_invalid_tickers_raise_with_suggestions(raw):
    with pytest.raises(TickerError) as exc:
        resolve(raw)
    assert exc.value.suggestions
