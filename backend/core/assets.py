"""Activos favoritos preconfigurados (se resuelven con el normalizador de tickers)."""

FAVORITES: list[dict[str, str]] = [
    {"ticker": "BINANCE:BTCUSDT", "label": "Bitcoin", "group": "Cripto"},
    {"ticker": "BINANCE:ETHUSDT", "label": "Ethereum", "group": "Cripto"},
    {"ticker": "BINANCE:SOLUSDT", "label": "Solana", "group": "Cripto"},
    {"ticker": "BINANCE:LINKUSDT", "label": "Chainlink", "group": "Cripto"},
    {"ticker": "FX:EURUSD", "label": "EUR/USD", "group": "Forex"},
    {"ticker": "COMEX:GC1!", "label": "Oro", "group": "Materias primas"},
    {"ticker": "ICEUS:CC1!", "label": "Cacao", "group": "Materias primas"},
    {"ticker": "NYMEX:CL1!", "label": "Petróleo WTI", "group": "Materias primas"},
]
