"""Normalizador de símbolos de TradingView -> proveedor de datos (CCXT o yfinance).

Acepta lo que se copia de TradingView (``BINANCE:BTCUSDT``, ``BYBIT:LINKUSDT.P``, ``FX:EURUSD``,
``OANDA:XAUUSD``, ``TVC:GOLD``, ``ICEUS:CC1!``, ``NASDAQ:AAPL``), URLs de TradingView, símbolos
internos (``BTC/USDT``) y símbolos crudos de yfinance (``EURUSD=X``, ``GC=F``, ``^GSPC``).

Es puramente offline (sin red) para poder previsualizar desde el dashboard al instante. La
existencia real del par se comprueba en ``data_loader`` al descargar.

Decisión de proyecto: para cripto se usan velas spot de Binance como base (más historia); los
tickers perpetuos (sufijo ``.P``) se enrutan al contrato USDT-M de Binance.
"""

from __future__ import annotations

import re
from dataclasses import asdict, dataclass, field
from typing import Literal
from urllib.parse import parse_qs, unquote, urlparse

Provider = Literal["ccxt", "yfinance"]
AssetClass = Literal["crypto", "forex", "metal", "energy", "agri", "index", "equity", "rates"]

DEFAULT_CRYPTO_EXCHANGE = "binance"

# Prefijos de exchange de TradingView -> id de CCXT
CRYPTO_EXCHANGES: dict[str, str] = {
    "BINANCE": "binance",
    "BINANCEUS": "binanceus",
    "BYBIT": "bybit",
    "OKX": "okx",
    "COINBASE": "coinbase",
    "KRAKEN": "kraken",
    "BITGET": "bitget",
    "KUCOIN": "kucoin",
    "BITSTAMP": "bitstamp",
    "MEXC": "mexc",
    "GATEIO": "gate",
    "BITFINEX": "bitfinex",
    "HTX": "htx",
    "HUOBI": "htx",
    "BINGX": "bingx",
    "CRYPTO": DEFAULT_CRYPTO_EXCHANGE,  # índices agregados de TradingView
    "CRYPTOCAP": DEFAULT_CRYPTO_EXCHANGE,
}

# Orden: los más largos primero para que "FDUSD" gane a "USD".
CRYPTO_QUOTES = ("FDUSD", "USDT", "USDC", "BUSD", "TUSD", "USDE", "DAI", "USD", "EUR", "GBP", "TRY",
                 "BRL", "BTC", "ETH", "BNB")

FX_BROKERS = {"FX", "FX_IDC", "OANDA", "FOREXCOM", "SAXO", "PEPPERSTONE", "ICMARKETS", "FXCM",
              "CAPITALCOM", "EIGHTCAP", "FXOPEN", "BLACKBULL", "VANTAGE", "EASYMARKETS", "TICKMILL"}

FIAT = {"USD", "EUR", "GBP", "JPY", "CHF", "AUD", "NZD", "CAD", "SEK", "NOK", "DKK", "PLN", "HUF",
        "CZK", "TRY", "ZAR", "MXN", "SGD", "HKD", "CNH", "CNY", "INR", "BRL", "ILS", "THB", "KRW"}

METALS_SPOT = {"XAU": ("GC=F", "Oro"), "XAG": ("SI=F", "Plata"), "XPT": ("PL=F", "Platino"),
               "XPD": ("PA=F", "Paladio")}

# TVC / CFDs comunes -> yfinance
TVC_MAP: dict[str, tuple[str, AssetClass, str, bool]] = {
    "GOLD": ("GC=F", "metal", "Oro", True),
    "SILVER": ("SI=F", "metal", "Plata", True),
    "PLATINUM": ("PL=F", "metal", "Platino", True),
    "PALLADIUM": ("PA=F", "metal", "Paladio", True),
    "COPPER": ("HG=F", "metal", "Cobre", True),
    "USOIL": ("CL=F", "energy", "Petróleo WTI", True),
    "WTI": ("CL=F", "energy", "Petróleo WTI", True),
    "UKOIL": ("BZ=F", "energy", "Petróleo Brent", True),
    "BRENT": ("BZ=F", "energy", "Petróleo Brent", True),
    "NATGAS": ("NG=F", "energy", "Gas natural", True),
    "COCOA": ("CC=F", "agri", "Cacao", True),
    "COFFEE": ("KC=F", "agri", "Café", True),
    "SUGAR": ("SB=F", "agri", "Azúcar", True),
    "DXY": ("DX-Y.NYB", "index", "Índice dólar", False),
    "SPX": ("^GSPC", "index", "S&P 500", False),
    "SPX500": ("^GSPC", "index", "S&P 500", True),
    "NDX": ("^NDX", "index", "Nasdaq 100", False),
    "NAS100": ("^NDX", "index", "Nasdaq 100", True),
    "DJI": ("^DJI", "index", "Dow Jones", False),
    "US30": ("^DJI", "index", "Dow Jones", True),
    "VIX": ("^VIX", "index", "VIX", False),
    "DAX": ("^GDAXI", "index", "DAX", False),
    "DE40": ("^GDAXI", "index", "DAX", True),
    "GER40": ("^GDAXI", "index", "DAX", True),
    "IBEX35": ("^IBEX", "index", "IBEX 35", False),
    "ESP35": ("^IBEX", "index", "IBEX 35", True),
    "NI225": ("^N225", "index", "Nikkei 225", False),
    "UKX": ("^FTSE", "index", "FTSE 100", False),
    "US10Y": ("^TNX", "rates", "Rendimiento T-Note 10 años", False),
}

FUTURES_EXCHANGES = {"ICEUS", "NYMEX", "COMEX", "CME", "CBOT", "CME_MINI", "CBOT_MINI", "NYMEX_MINI",
                     "COMEX_MINI", "ICEEUR", "ICE"}

# Raíz del continuo de TradingView -> (raíz Yahoo, clase, nombre)
FUTURES_ROOTS: dict[str, tuple[str, AssetClass, str]] = {
    "CC": ("CC", "agri", "Cacao"), "KC": ("KC", "agri", "Café"), "SB": ("SB", "agri", "Azúcar"),
    "CT": ("CT", "agri", "Algodón"), "OJ": ("OJ", "agri", "Zumo de naranja"),
    "ZC": ("ZC", "agri", "Maíz"), "ZW": ("ZW", "agri", "Trigo"), "ZS": ("ZS", "agri", "Soja"),
    "ZL": ("ZL", "agri", "Aceite de soja"), "ZM": ("ZM", "agri", "Harina de soja"),
    "LE": ("LE", "agri", "Ganado vivo"), "HE": ("HE", "agri", "Cerdo magro"),
    "CL": ("CL", "energy", "Petróleo WTI"), "MCL": ("MCL", "energy", "Micro WTI"),
    "BRN": ("BZ", "energy", "Petróleo Brent"), "BZ": ("BZ", "energy", "Petróleo Brent"),
    "NG": ("NG", "energy", "Gas natural"), "HO": ("HO", "energy", "Heating oil"),
    "RB": ("RB", "energy", "Gasolina RBOB"),
    "GC": ("GC", "metal", "Oro"), "MGC": ("MGC", "metal", "Micro oro"), "SI": ("SI", "metal", "Plata"),
    "HG": ("HG", "metal", "Cobre"), "PL": ("PL", "metal", "Platino"), "PA": ("PA", "metal", "Paladio"),
    "ES": ("ES", "index", "E-mini S&P 500"), "MES": ("MES", "index", "Micro S&P 500"),
    "NQ": ("NQ", "index", "E-mini Nasdaq 100"), "MNQ": ("MNQ", "index", "Micro Nasdaq 100"),
    "YM": ("YM", "index", "E-mini Dow"), "RTY": ("RTY", "index", "E-mini Russell 2000"),
    "ZN": ("ZN", "rates", "T-Note 10 años"), "ZB": ("ZB", "rates", "T-Bond 30 años"),
    "6E": ("6E", "forex", "Futuro EUR/USD"), "6J": ("6J", "forex", "Futuro JPY/USD"),
    "6B": ("6B", "forex", "Futuro GBP/USD"), "DX": ("DX", "index", "Futuro índice dólar"),
}

EQUITY_SUFFIX = {"NASDAQ": "", "NYSE": "", "AMEX": "", "ARCA": "", "NYSEARCA": "", "BATS": "",
                 "CBOE": "", "OTC": "", "BME": ".MC", "XETR": ".DE", "FWB": ".F", "LSE": ".L",
                 "EURONEXT": ".PA", "MIL": ".MI", "SIX": ".SW", "TSX": ".TO", "ASX": ".AX",
                 "TSE": ".T", "HKEX": ".HK"}

# Costes por defecto (en %) por clase de activo; se pueden sobrescribir en el dashboard.
COST_DEFAULTS: dict[str, dict[str, float]] = {
    "crypto": {"commission_pct": 0.04, "slippage_pct": 0.02, "swap_long_daily_pct": 0.03,
               "swap_short_daily_pct": 0.03},
    "forex": {"commission_pct": 0.0, "slippage_pct": 0.01, "swap_long_daily_pct": 0.01,
              "swap_short_daily_pct": 0.01},
    "metal": {"commission_pct": 0.01, "slippage_pct": 0.02, "swap_long_daily_pct": 0.02,
              "swap_short_daily_pct": 0.02},
    "energy": {"commission_pct": 0.01, "slippage_pct": 0.03, "swap_long_daily_pct": 0.02,
               "swap_short_daily_pct": 0.02},
    "agri": {"commission_pct": 0.01, "slippage_pct": 0.05, "swap_long_daily_pct": 0.02,
             "swap_short_daily_pct": 0.02},
    "index": {"commission_pct": 0.01, "slippage_pct": 0.02, "swap_long_daily_pct": 0.02,
              "swap_short_daily_pct": 0.02},
    "equity": {"commission_pct": 0.05, "slippage_pct": 0.02, "swap_long_daily_pct": 0.02,
               "swap_short_daily_pct": 0.02},
    "rates": {"commission_pct": 0.01, "slippage_pct": 0.02, "swap_long_daily_pct": 0.01,
              "swap_short_daily_pct": 0.01},
}


class TickerError(ValueError):
    def __init__(self, message: str, suggestions: list[str] | None = None):
        super().__init__(message)
        self.suggestions = suggestions or []


@dataclass
class ResolvedSymbol:
    input: str
    provider: Provider
    provider_symbol: str
    display_name: str
    asset_class: AssetClass
    market_type: Literal["spot", "swap", "future", "cfd_proxy", "index"] = "spot"
    exchange_id: str | None = None  # id CCXT (solo cripto)
    fallback_exchange_id: str | None = None  # exchange original si el par no existe en Binance
    tv_exchange: str | None = None
    is_proxy: bool = False
    notes: list[str] = field(default_factory=list)
    cost_defaults: dict[str, float] = field(default_factory=dict)

    @property
    def cache_key(self) -> str:
        parts = [self.provider, self.exchange_id or "", self.provider_symbol]
        return re.sub(r"[^A-Za-z0-9_.-]+", "_", "_".join(p for p in parts if p))

    def to_dict(self) -> dict:
        d = asdict(self)
        d["cache_key"] = self.cache_key
        return d


def _finish(rs: ResolvedSymbol) -> ResolvedSymbol:
    rs.cost_defaults = dict(COST_DEFAULTS[rs.asset_class])
    return rs


def _extract_from_url(raw: str) -> str:
    if "tradingview.com" not in raw.lower():
        return raw
    url = urlparse(raw if "://" in raw else "https://" + raw)
    qs = parse_qs(url.query)
    if "symbol" in qs:
        return unquote(qs["symbol"][0])
    m = re.search(r"/symbols/([^/?#]+)", url.path)
    if m:
        slug = unquote(m.group(1))
        return slug.replace("-", ":", 1) if "-" in slug else slug
    raise TickerError(f"No se pudo extraer el símbolo de la URL: {raw}")


def _split_crypto(sym: str) -> tuple[str, str] | None:
    if "/" in sym:
        base, quote = sym.split("/", 1)
        quote = quote.split(":", 1)[0]
        return (base, quote) if base and quote else None
    for q in CRYPTO_QUOTES:
        if sym.endswith(q) and len(sym) > len(q):
            return sym[: -len(q)], q
    return None


def _crypto(raw: str, tv_exchange: str | None, sym: str, perp: bool) -> ResolvedSymbol:
    pair = _split_crypto(sym)
    if pair is None:
        raise TickerError(f"No se reconoce el par cripto '{sym}'", ["BINANCE:BTCUSDT", "BTC/USDT"])
    base, quote = pair
    notes: list[str] = []
    is_proxy = False
    original_ex = CRYPTO_EXCHANGES.get(tv_exchange or "", DEFAULT_CRYPTO_EXCHANGE)
    if quote == "USD":
        quote = "USDT"
        is_proxy = True
        notes.append("Cotización USD sustituida por USDT (Binance).")
    if perp:
        if quote not in ("USDT", "USDC"):
            raise TickerError(f"Perpetuo '{sym}.P' no soportado (solo USDT-M/USDC-M)", [f"{base}USDT.P"])
        symbol = f"{base}/{quote}:{quote}"
        market_type = "swap"
        notes.append("Perpetuo: velas del contrato USDT-M de Binance.")
    else:
        symbol = f"{base}/{quote}"
        market_type = "spot"
    if original_ex != DEFAULT_CRYPTO_EXCHANGE:
        notes.append(f"Datos de Binance (base del proyecto); si el par no existe se usará {original_ex}.")
    return _finish(ResolvedSymbol(
        input=raw, provider="ccxt", provider_symbol=symbol, display_name=f"{base}/{quote}" + (" Perp" if perp else ""),
        asset_class="crypto", market_type=market_type, exchange_id=DEFAULT_CRYPTO_EXCHANGE,
        fallback_exchange_id=original_ex if original_ex != DEFAULT_CRYPTO_EXCHANGE else None,
        tv_exchange=tv_exchange, is_proxy=is_proxy, notes=notes,
    ))


def _forex_or_metal(raw: str, tv_exchange: str | None, sym: str) -> ResolvedSymbol | None:
    if len(sym) != 6 or not sym.isalpha():
        return None
    base, quote = sym[:3], sym[3:]
    if base in METALS_SPOT and quote == "USD":
        yf_sym, name = METALS_SPOT[base]
        return _finish(ResolvedSymbol(
            input=raw, provider="yfinance", provider_symbol=yf_sym, display_name=f"{name} ({base}/USD)",
            asset_class="metal", market_type="cfd_proxy", tv_exchange=tv_exchange, is_proxy=True,
            notes=[f"{base}/USD spot aproximado con el futuro continuo {yf_sym} (yfinance no ofrece spot fiable)."],
        ))
    if base in METALS_SPOT:
        raise TickerError(f"Metal en {quote} no soportado; usa {base}USD", [f"OANDA:{base}USD"])
    if base in FIAT and quote in FIAT:
        return _finish(ResolvedSymbol(
            input=raw, provider="yfinance", provider_symbol=f"{base}{quote}=X", display_name=f"{base}/{quote}",
            asset_class="forex", market_type="spot", tv_exchange=tv_exchange,
        ))
    return None


def _future(raw: str, tv_exchange: str | None, sym: str) -> ResolvedSymbol:
    m = re.fullmatch(r"([A-Z0-9]+?)(\d)!", sym)
    if not m:
        raise TickerError(f"Futuro continuo no reconocido: '{sym}'", ["ICEUS:CC1!", "NYMEX:CL1!"])
    root, nth = m.group(1), int(m.group(2))
    yf_root, cls, name = FUTURES_ROOTS.get(root, (root, "agri", root))
    notes = []
    if root not in FUTURES_ROOTS:
        notes.append(f"Raíz '{root}' no está en la tabla; se intenta {root}=F en yfinance.")
        cls = "index"
    if nth != 1:
        notes.append(f"yfinance solo ofrece el contrato front-month: se usa {yf_root}=F en lugar de {sym}.")
    return _finish(ResolvedSymbol(
        input=raw, provider="yfinance", provider_symbol=f"{yf_root}=F", display_name=f"{name} (continuo)",
        asset_class=cls, market_type="future", tv_exchange=tv_exchange, is_proxy=nth != 1, notes=notes,
    ))


def _yf_raw(raw: str, sym: str) -> ResolvedSymbol:
    if sym.endswith("=X"):
        return _finish(ResolvedSymbol(input=raw, provider="yfinance", provider_symbol=sym,
                                      display_name=sym[:-2], asset_class="forex"))
    if sym.endswith("=F"):
        root = sym[:-2]
        _, cls, name = FUTURES_ROOTS.get(root, (root, "index", root))
        return _finish(ResolvedSymbol(input=raw, provider="yfinance", provider_symbol=sym,
                                      display_name=name, asset_class=cls, market_type="future"))
    return _finish(ResolvedSymbol(input=raw, provider="yfinance", provider_symbol=sym, display_name=sym,
                                  asset_class="index", market_type="index"))


def resolve(raw: str) -> ResolvedSymbol:
    """Convierte cualquier ticker soportado a un :class:`ResolvedSymbol`."""
    if raw is None or not raw.strip():
        raise TickerError("Ticker vacío", ["BINANCE:BTCUSDT", "FX:EURUSD", "ICEUS:CC1!"])
    original = raw.strip()
    text = _extract_from_url(original).strip().upper().replace(" ", "")

    # yfinance crudo (antes de partir por ':' porque '^' y '=' no aparecen en TradingView)
    if text.startswith("^") or text.endswith("=X") or text.endswith("=F") or text == "DX-Y.NYB":
        return _yf_raw(original, text)

    tv_exchange: str | None = None
    sym = text
    if ":" in text and "/" not in text.split(":", 1)[0]:
        tv_exchange, sym = text.split(":", 1)
    perp = False
    if sym.endswith(".P"):
        perp, sym = True, sym[:-2]
    elif "/" in sym and ":" in sym:  # formato unificado CCXT de swap: BTC/USDT:USDT
        perp = True

    if tv_exchange in CRYPTO_EXCHANGES:
        return _crypto(original, tv_exchange, sym, perp)
    if tv_exchange in FX_BROKERS:
        res = _forex_or_metal(original, tv_exchange, sym)
        if res:
            return res
        if sym in TVC_MAP:  # p. ej. OANDA:SPX500USD no, pero CAPITALCOM:GOLD sí
            tv_exchange = "TVC"
        else:
            raise TickerError(f"Símbolo de broker no reconocido: '{text}'", ["FX:EURUSD", "OANDA:XAUUSD"])
    if tv_exchange == "TVC" or (tv_exchange is None and sym in TVC_MAP):
        if sym not in TVC_MAP:
            raise TickerError(f"Símbolo TVC no soportado: '{sym}'", [f"TVC:{k}" for k in list(TVC_MAP)[:6]])
        yf_sym, cls, name, proxy = TVC_MAP[sym]
        notes = [f"{sym} aproximado con {yf_sym} en yfinance."] if proxy else []
        mtype = "index" if cls in ("index", "rates") and not proxy else "cfd_proxy"
        return _finish(ResolvedSymbol(input=original, provider="yfinance", provider_symbol=yf_sym,
                                      display_name=name, asset_class=cls, market_type=mtype,
                                      tv_exchange="TVC", is_proxy=proxy, notes=notes))
    if tv_exchange in FUTURES_EXCHANGES or (tv_exchange is None and sym.endswith("!")):
        return _future(original, tv_exchange, sym)
    if tv_exchange in EQUITY_SUFFIX:
        return _finish(ResolvedSymbol(
            input=original, provider="yfinance", provider_symbol=sym.replace(".", "-") + EQUITY_SUFFIX[tv_exchange],
            display_name=sym, asset_class="equity", tv_exchange=tv_exchange,
            notes=["EURONEXT se asume París (.PA)."] if tv_exchange == "EURONEXT" else [],
        ))
    if tv_exchange is not None:
        raise TickerError(f"Exchange de TradingView no soportado: '{tv_exchange}'",
                          ["BINANCE:BTCUSDT", "FX:EURUSD", "OANDA:XAUUSD", "ICEUS:CC1!"])

    # Sin prefijo: forex/metal > cripto > acción
    res = _forex_or_metal(original, None, sym)
    if res:
        return res
    if "/" in sym or _split_crypto(sym):
        return _crypto(original, None, sym, perp)
    if re.fullmatch(r"[A-Z][A-Z0-9.\-]{0,9}", sym):
        return _finish(ResolvedSymbol(input=original, provider="yfinance", provider_symbol=sym,
                                      display_name=sym, asset_class="equity",
                                      notes=["Sin prefijo de exchange: se asume acción en yfinance."]))
    raise TickerError(f"Ticker no reconocido: '{original}'", ["BINANCE:BTCUSDT", "FX:EURUSD", "ICEUS:CC1!"])
