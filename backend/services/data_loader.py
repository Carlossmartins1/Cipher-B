"""Descargador unificado de velas OHLCV con caché Parquet incremental.

- Cripto: CCXT público (Binance spot por defecto; perpetuos USDT-M para tickers ``.P``).
- Forex / materias primas / índices / acciones: yfinance.
- Acepta tickers de TradingView: se normalizan con :mod:`services.ticker_normalizer`.

Solo se cachean timeframes nativos del proveedor en
``data_cache/{provider}/{cache_key}_{tf}.parquet``. Los timeframes no nativos (``3h`` en Binance;
``2h/3h/4h`` en yfinance) se resamplean al vuelo desde 1h, anclados a UTC.

Nunca se devuelve la vela en formación: solo velas cuyo cierre ya ha ocurrido.
"""

from __future__ import annotations

import logging
import threading
from collections import OrderedDict
from collections.abc import Callable
from dataclasses import asdict, dataclass, field, replace
from datetime import UTC, datetime, timedelta
from pathlib import Path

import pandas as pd

from core.config import (
    CCXT_DEFAULT_START,
    DATA_CACHE_DIR,
    NATIVE_TIMEFRAMES,
    TIMEFRAMES,
    YF_DAILY_DEFAULT_START,
    YF_INTRADAY_MAX_DAYS,
)
from services.ticker_normalizer import ResolvedSymbol, resolve

log = logging.getLogger(__name__)

OHLCV_COLUMNS = ["open", "high", "low", "close", "volume"]
Fetcher = Callable[[ResolvedSymbol, str, pd.Timestamp, pd.Timestamp], tuple[pd.DataFrame, str]]


class DataError(RuntimeError):
    pass


@dataclass
class Coverage:
    ticker: str
    provider_symbol: str
    source: str
    timeframe: str
    native_timeframe: str
    resampled: bool
    first: str | None
    last: str | None
    bars: int
    partial_buckets: int = 0
    repaired_bars: int = 0
    missing_bars: int | None = None
    warnings: list[str] = field(default_factory=list)

    def to_dict(self) -> dict:
        return asdict(self)


def _utcnow() -> pd.Timestamp:
    return pd.Timestamp(datetime.now(UTC))


def _to_ts(value, default: pd.Timestamp | None = None) -> pd.Timestamp | None:
    if value is None or value == "":
        return default
    ts = pd.Timestamp(value)
    return ts.tz_localize("UTC") if ts.tzinfo is None else ts.tz_convert("UTC")


def _empty() -> pd.DataFrame:
    return pd.DataFrame(columns=OHLCV_COLUMNS, index=pd.DatetimeIndex([], tz="UTC", name="time"), dtype=float)


def _normalize_frame(df: pd.DataFrame) -> pd.DataFrame:
    if df is None or df.empty:
        return _empty()
    df = df[OHLCV_COLUMNS].astype(float)
    idx = pd.DatetimeIndex(df.index)
    idx = idx.tz_localize("UTC") if idx.tz is None else idx.tz_convert("UTC")
    df.index = idx.rename("time")
    df = df[~df.index.duplicated(keep="last")].sort_index()
    return df


# ---------------------------------------------------------------------------------------------
# Proveedores
# ---------------------------------------------------------------------------------------------

_exchanges: dict[str, object] = {}
_exchanges_lock = threading.Lock()


def _ccxt_exchange(exchange_id: str):
    import ccxt

    with _exchanges_lock:
        if exchange_id not in _exchanges:
            ex = getattr(ccxt, exchange_id)({"enableRateLimit": True, "timeout": 30000})
            ex.load_markets()
            _exchanges[exchange_id] = ex
        return _exchanges[exchange_id]


def fetch_ccxt(rs: ResolvedSymbol, tf: str, since: pd.Timestamp, until: pd.Timestamp) -> tuple[pd.DataFrame, str]:
    candidates = [rs.exchange_id or "binance"] + ([rs.fallback_exchange_id] if rs.fallback_exchange_id else [])
    last_err: Exception | None = None
    for ex_id in candidates:
        try:
            ex = _ccxt_exchange(ex_id)
        except Exception as e:  # red / geobloqueo
            last_err = e
            continue
        if rs.provider_symbol not in ex.markets:
            last_err = DataError(f"{rs.provider_symbol} no existe en {ex_id}")
            continue
        tf_ms = TIMEFRAMES[tf] * 1000
        since_ms, until_ms = int(since.timestamp() * 1000), int(until.timestamp() * 1000)
        rows: list[list[float]] = []
        while since_ms < until_ms:
            batch = ex.fetch_ohlcv(rs.provider_symbol, tf, since=since_ms, limit=1000)
            if not batch:
                break
            rows.extend(batch)
            nxt = batch[-1][0] + tf_ms
            if nxt <= since_ms:
                break
            since_ms = nxt
        df = pd.DataFrame(rows, columns=["ts", *OHLCV_COLUMNS])
        df.index = pd.to_datetime(df.pop("ts"), unit="ms", utc=True)
        return _normalize_frame(df), f"ccxt:{ex_id}"
    raise DataError(f"No se pudo descargar {rs.provider_symbol} vía CCXT: {last_err}")


def fetch_yfinance(rs: ResolvedSymbol, tf: str, since: pd.Timestamp, until: pd.Timestamp) -> tuple[pd.DataFrame, str]:
    import yfinance as yf

    ticker = yf.Ticker(rs.provider_symbol)
    frames = []
    if tf == "1d":
        raw = ticker.history(start=since.strftime("%Y-%m-%d"), end=(until + pd.Timedelta(days=1)).strftime("%Y-%m-%d"),
                             interval="1d", auto_adjust=False, actions=False)
        if not raw.empty:
            # Barras diarias: fecha local de la sesión -> 00:00 UTC
            raw.index = pd.DatetimeIndex(raw.index.tz_localize(None).normalize()).tz_localize("UTC")
            frames.append(raw)
    else:
        floor = _utcnow() - pd.Timedelta(days=YF_INTRADAY_MAX_DAYS)
        start = max(since, floor)
        while start < until:
            end = min(start + pd.Timedelta(days=700), until)
            raw = ticker.history(start=start.to_pydatetime(), end=end.to_pydatetime(), interval=tf,
                                 auto_adjust=False, actions=False)
            if not raw.empty:
                frames.append(raw)
            start = end
    if not frames:
        return _empty(), "yfinance"
    df = pd.concat(frames).rename(columns=str.lower)
    if "volume" not in df:
        df["volume"] = 0.0
    return _normalize_frame(df), "yfinance"


DEFAULT_FETCHERS: dict[str, Fetcher] = {"ccxt": fetch_ccxt, "yfinance": fetch_yfinance}


# ---------------------------------------------------------------------------------------------
# Limpieza / resample
# ---------------------------------------------------------------------------------------------

def drop_unclosed(df: pd.DataFrame, tf: str, now: pd.Timestamp) -> pd.DataFrame:
    """Elimina velas cuyo cierre (apertura + duración) es posterior a ``now``."""
    if df.empty:
        return df
    closes = df.index + pd.Timedelta(seconds=TIMEFRAMES[tf])
    return df[closes <= now]


def sanitize(df: pd.DataFrame) -> tuple[pd.DataFrame, int]:
    """Quita filas inválidas y repara high/low inconsistentes. Devuelve (df, nº filas reparadas)."""
    df = df.dropna(subset=["open", "high", "low", "close"])
    df = df[(df[["open", "high", "low", "close"]] > 0).all(axis=1)].copy()
    hi = df[["open", "high", "low", "close"]].max(axis=1)
    lo = df[["open", "high", "low", "close"]].min(axis=1)
    repaired = int(((df["high"] < hi) | (df["low"] > lo)).sum())
    df["high"], df["low"] = hi, lo
    df["volume"] = df["volume"].fillna(0.0)
    return df, repaired


def resample_ohlcv(df_1h: pd.DataFrame, tf: str, now: pd.Timestamp | None = None) -> tuple[pd.DataFrame, int]:
    """Resamplea velas de 1h a ``tf`` (anclado a la época UTC: 00:00, 03:00, 06:00... para 3h).

    Se conservan los buckets parciales de mercados con sesión (como TradingView), pero se descarta
    el último bucket si aún no ha cerrado. Devuelve (df, nº de buckets parciales).
    """
    if df_1h.empty:
        return df_1h, 0
    rule = f"{TIMEFRAMES[tf] // 3600}h" if tf != "1d" else "1D"
    agg = df_1h.resample(rule, origin="epoch", label="left", closed="left").agg(
        {"open": "first", "high": "max", "low": "min", "close": "last", "volume": "sum"}
    )
    counts = df_1h["close"].resample(rule, origin="epoch", label="left", closed="left").count()
    agg = agg[counts > 0]
    counts = counts[counts > 0]
    expected = TIMEFRAMES[tf] // 3600
    # Un bucket es definitivo si su ventana ya terminó (en reloj real, o según la última vela 1h).
    bucket_end = agg.index + pd.Timedelta(seconds=TIMEFRAMES[tf])
    limit = now if now is not None else df_1h.index[-1] + pd.Timedelta(hours=1)
    keep = bucket_end <= limit
    agg, counts = agg[keep], counts[keep]
    partial = int((counts < expected).sum())
    return agg, partial


# ---------------------------------------------------------------------------------------------
# Cargador con caché
# ---------------------------------------------------------------------------------------------

N_LOCKS = 64
FAILURE_TTL = pd.Timedelta(minutes=10)
MAX_FAILURES = 512


class DataLoader:
    def __init__(self, cache_dir: Path = DATA_CACHE_DIR, fetchers: dict[str, Fetcher] | None = None,
                 clock: Callable[[], pd.Timestamp] = _utcnow):
        self.cache_dir = Path(cache_dir)
        self.fetchers = fetchers or DEFAULT_FETCHERS
        self.clock = clock
        # Pool fijo de locks (por hash de la ruta): la memoria no crece con cada ticker pedido.
        self._locks = [threading.Lock() for _ in range(N_LOCKS)]
        # Descargas sin datos recientes: {ruta: (cuándo, mensaje)}. Evita repetir la petición.
        self._failures: OrderedDict[str, tuple[pd.Timestamp, str]] = OrderedDict()
        self._failures_guard = threading.Lock()

    def _lock(self, key: str) -> threading.Lock:
        return self._locks[hash(key) % N_LOCKS]

    def _recent_failure(self, key: str, now: pd.Timestamp) -> str | None:
        with self._failures_guard:
            hit = self._failures.get(key)
            if hit is None:
                return None
            if now - hit[0] >= FAILURE_TTL:
                del self._failures[key]
                return None
            return hit[1]

    def _remember_failure(self, key: str, now: pd.Timestamp, message: str) -> None:
        with self._failures_guard:
            self._failures[key] = (now, message)
            self._failures.move_to_end(key)
            while len(self._failures) > MAX_FAILURES:
                self._failures.popitem(last=False)

    def cache_path(self, rs: ResolvedSymbol, tf: str) -> Path:
        return self.cache_dir / rs.provider / f"{rs.cache_key}_{tf}.parquet"

    def _cached_variant(self, rs: ResolvedSymbol, tf: str) -> ResolvedSymbol:
        """Símbolo fijado al exchange cuya caché ya existe (Binance primero, luego el de respaldo).

        Así la actualización incremental pide velas al mismo exchange que dio el histórico.
        """
        if rs.provider != "ccxt":
            return rs
        for ex_id in (rs.exchange_id or "binance", rs.fallback_exchange_id):
            if ex_id is None:
                continue
            pinned = replace(rs, exchange_id=ex_id, fallback_exchange_id=None)
            if self.cache_path(pinned, tf).exists():
                return pinned
        return rs

    @staticmethod
    def _served_by(rs: ResolvedSymbol, source: str) -> ResolvedSymbol:
        """Símbolo con el exchange que realmente devolvió los datos (``source`` = ``ccxt:<id>``)."""
        if rs.provider != "ccxt" or not source.startswith("ccxt:"):
            return rs
        return replace(rs, exchange_id=source.split(":", 1)[1], fallback_exchange_id=None)

    def _default_start(self, rs: ResolvedSymbol, tf: str, now: pd.Timestamp) -> pd.Timestamp:
        if rs.provider == "ccxt":
            return _to_ts(CCXT_DEFAULT_START)
        if tf == "1d":
            return _to_ts(YF_DAILY_DEFAULT_START)
        return now - pd.Timedelta(days=YF_INTRADAY_MAX_DAYS)

    def load_native(self, rs: ResolvedSymbol, tf: str, start: pd.Timestamp | None,
                    refresh: bool = True) -> tuple[pd.DataFrame, str]:
        key = str(self.cache_path(rs, tf))
        now = self.clock()
        step = pd.Timedelta(seconds=TIMEFRAMES[tf])
        fetch = self.fetchers[rs.provider]
        with self._lock(key):
            rs = self._cached_variant(rs, tf)
            path = self.cache_path(rs, tf)
            cached = pd.read_parquet(path) if path.exists() else _empty()
            source = cached.attrs.get("source", rs.provider) if not cached.empty else rs.provider
            source = str(source)
            parts = [cached]
            want_start = start or self._default_start(rs, tf, now)
            if cached.empty:
                failed = self._recent_failure(key, now)
                if failed is not None:
                    raise DataError(failed)
                try:
                    fresh, source = fetch(rs, tf, want_start, now)
                except DataError as e:
                    self._remember_failure(key, now, str(e))
                    raise
                if fresh.empty:
                    msg = f"Sin datos para {rs.provider_symbol} ({tf}) en {rs.provider}"
                    self._remember_failure(key, now, msg)
                    raise DataError(msg)
                rs = self._served_by(rs, source)
                path = self.cache_path(rs, tf)
                parts.append(fresh)
            else:
                first, last = cached.index[0], cached.index[-1]
                if want_start < first - step and (rs.provider == "ccxt" or tf == "1d"):
                    older, source = fetch(rs, tf, want_start, first)  # backfill
                    parts.append(older)
                if refresh and last + 2 * step <= now:  # hay al menos una vela nueva cerrada
                    newer, source = fetch(rs, tf, last - 2 * step, now)
                    parts.append(newer)
            merged = pd.concat([p for p in parts if not p.empty]) if any(not p.empty for p in parts) else _empty()
            merged = _normalize_frame(merged)
            merged = drop_unclosed(merged, tf, now)
            if merged.empty:
                raise DataError(f"Sin datos para {rs.provider_symbol} ({tf}) en {rs.provider}")
            if len(merged) != len(cached) or not merged.index.equals(cached.index):
                path.parent.mkdir(parents=True, exist_ok=True)
                merged.attrs = {"source": source}
                merged.to_parquet(path)
            return merged, source

    def load(self, ticker: str | ResolvedSymbol, tf: str, start=None, end=None,
             refresh: bool = True) -> tuple[pd.DataFrame, Coverage]:
        if tf not in TIMEFRAMES:
            raise DataError(f"Timeframe no soportado: {tf}. Usa {list(TIMEFRAMES)}")
        rs = ticker if isinstance(ticker, ResolvedSymbol) else resolve(ticker)
        start_ts, end_ts = _to_ts(start), _to_ts(end)
        native_tf = tf if tf in NATIVE_TIMEFRAMES[rs.provider] else "1h"
        native, source = self.load_native(rs, native_tf, start_ts, refresh=refresh)
        partial = 0
        if native_tf != tf:
            df, partial = resample_ohlcv(native, tf, now=self.clock())
        else:
            df = native
        df, repaired = sanitize(df)
        if start_ts is not None:
            df = df[df.index >= start_ts]
        if end_ts is not None:
            df = df[df.index <= end_ts]
        if df.empty:
            raise DataError(f"No hay velas de {rs.provider_symbol} {tf} en el rango solicitado")

        warnings = list(rs.notes)
        if rs.provider == "yfinance" and native_tf == "1h":
            warnings.append(f"yfinance solo ofrece ~{YF_INTRADAY_MAX_DAYS + 1} días de velas 1h; "
                            f"histórico disponible desde {df.index[0]:%Y-%m-%d}.")
        if start_ts is not None and df.index[0] - start_ts > pd.Timedelta(days=7):
            warnings.append(f"Datos disponibles desde {df.index[0]:%Y-%m-%d} (pedido {start_ts:%Y-%m-%d}).")
        missing = None
        if rs.asset_class == "crypto":
            expected = int((df.index[-1] - df.index[0]) / pd.Timedelta(seconds=TIMEFRAMES[tf])) + 1
            missing = max(expected - len(df), 0)
            if missing:
                warnings.append(f"{missing} velas ausentes en el histórico (huecos del exchange).")
        cov = Coverage(
            ticker=rs.input, provider_symbol=rs.provider_symbol, source=source, timeframe=tf,
            native_timeframe=native_tf, resampled=native_tf != tf, first=df.index[0].isoformat(),
            last=df.index[-1].isoformat(), bars=len(df), partial_buckets=partial, repaired_bars=repaired,
            missing_bars=missing, warnings=warnings,
        )
        return df, cov


_default_loader: DataLoader | None = None


def get_loader() -> DataLoader:
    global _default_loader
    if _default_loader is None:
        _default_loader = DataLoader()
    return _default_loader


def load_ohlcv(ticker: str | ResolvedSymbol, tf: str, start=None, end=None) -> tuple[pd.DataFrame, Coverage]:
    """Punto de entrada: acepta tickers de TradingView, símbolos internos o de yfinance."""
    return get_loader().load(ticker, tf, start, end)


def bars_per_year(index: pd.DatetimeIndex) -> float:
    """Barras/año estimadas de los propios datos (24/7 en cripto vs sesiones en FX/futuros)."""
    if len(index) < 2:
        return float("nan")
    years = (index[-1] - index[0]) / timedelta(days=365.25)
    return float(len(index) / years) if years > 0 else float("nan")


