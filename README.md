# Cipher-B Quant Lab

Plataforma local de análisis cuantitativo para estrategias basadas en **VuManChu Cipher B + Divergences**:
backtesting con fricción realista, Grid Search con validación In-Sample / Out-of-Sample (holdout 70/30 o
walk-forward rolling) y simulación de Montecarlo.

- `backend/` — Python 3.11+, FastAPI, Pandas/NumPy, CCXT, yfinance, caché Parquet.
- `frontend/` — Next.js (App Router), TypeScript estricto, Tailwind, shadcn/ui, Apache ECharts.
- `docs/cipher_b.pine` — fuente de verdad del indicador (copia de `docs/Cipher-B.txt`).

## Arranque

### Rápido (macOS)

Doble clic en **`Iniciar_Cipher_B.command`**: arranca backend y frontend en segundo plano (creando el
`.venv` e instalando dependencias la primera vez) y abre <http://localhost:3000>. Logs en `logs/`.

Para detenerlo: doble clic en **`Detener_Cipher_B.command`** (libera los puertos 8000 y 3000).

### Backend (puerto 8000)

```bash
cd backend
python3 -m venv .venv                 # solo la primera vez
.venv/bin/pip install -r requirements.txt
.venv/bin/uvicorn app.main:app --reload --port 8000
```

Documentación interactiva de la API: <http://localhost:8000/docs>

### Frontend (puerto 3000)

Requiere Node ≥ 20 (el proyecto fija Node 22 en `frontend/.nvmrc`).

```bash
cd frontend
nvm use                               # carga Node 22
npm install                           # solo la primera vez
npm run dev
```

Abre <http://localhost:3000>. El frontend llama al backend en `http://localhost:8000`
(configurable con `NEXT_PUBLIC_API_URL`).

### Tests y utilidades

```bash
cd backend
.venv/bin/pytest                      # 130 tests sin red
.venv/bin/pytest -m network           # descargas reales (Binance + yfinance)

cd frontend
npm run gen:types                     # regenera lib/api-types.ts desde /openapi.json (backend arrancado)
npm run typecheck && npm run lint && npm run build
```

## Endpoints

| Método | Ruta | Descripción |
|---|---|---|
| GET | `/api/health` | Estado |
| GET | `/api/assets` | Favoritos preconfigurados, timeframes y gatillos |
| GET | `/api/symbols/resolve?ticker=` | Normaliza un ticker de TradingView (sin red) |
| GET | `/api/signals?ticker&tf&start&end&limit` | Señales de Cipher B en la vela de confirmación, para cotejar con TradingView |
| POST | `/api/backtest` | Backtest completo + IS/OOS + Montecarlo |
| POST | `/api/optimize` | Lanza un Grid Search en segundo plano → `job_id` |
| GET / DELETE | `/api/optimize/{job_id}` | Progreso/resultado o cancelación |

## Tickers de TradingView

Se puede pegar cualquier símbolo copiado de TradingView (o la URL del gráfico). El normalizador
(`backend/services/ticker_normalizer.py`) quita el prefijo del exchange y lo enruta:

| Ejemplo | Proveedor | Símbolo |
|---|---|---|
| `BINANCE:BTCUSDT`, `BYBIT:LINKUSDT`, `BTC/USDT` | CCXT (Binance spot) | `BTC/USDT`, `LINK/USDT` |
| `BYBIT:LINKUSDT.P` | CCXT (Binance USDT-M) | `LINK/USDT:USDT` |
| `FX:EURUSD`, `OANDA:GBPUSD` | yfinance | `EURUSD=X` |
| `OANDA:XAUUSD`, `TVC:GOLD` | yfinance (proxy de futuros) | `GC=F` |
| `ICEUS:CC1!`, `NYMEX:CL1!`, `COMEX:GC1!` | yfinance | `CC=F`, `CL=F`, `GC=F` |
| `NASDAQ:AAPL`, `BME:SAN` | yfinance | `AAPL`, `SAN.MC` |

Los activos cripto usan velas spot de Binance (más historia) aunque el ticker venga de otro exchange; si el par
no existe en Binance se usa el exchange original. El dashboard marca como **proxy** los casos aproximados
(p. ej. oro spot → futuro continuo).

## Reglas de ingeniería implementadas

- **Cero look-ahead:** divergencias y punto dorado (fractales de 5 velas con `offset = -2` en Pine) se
  confirman al cierre de la vela `t`, nunca en el pivote `t-2`. Verificado con tests de invariancia por
  truncado y con una implementación de referencia vela a vela del Pine (`backend/tests/`).
- **Ejecución:** entradas y salidas por señal al `open` de `t+1`. SL = `atr_sl_mult × ATR(14)`; TP por ratio
  R:B; si una vela toca SL y TP se asume el SL; los gaps se ejecutan al open.
- **Fricción:** comisión por lado, slippage adverso en cada ejecución y funding/swap diario por día completo
  cuando la operación supera 24 h. Valores por defecto según la clase de activo, editables en el dashboard.
- **Caché:** velas en `backend/data_cache/{proveedor}/*.parquet` con actualización incremental; nunca se
  usa la vela en formación.
- **Validación:** 70% In-Sample / 30% Out-of-Sample siempre; Montecarlo con percentiles P5/P25/P50/P75/P95.

## Limitaciones conocidas

- **yfinance intradía:** Yahoo solo sirve velas de 1h de los últimos ~730 días, así que Forex, metales,
  energía y cacao en 1h/2h/3h/4h tienen unos 2 años de historia (1d tiene décadas). La caché acumula historia
  hacia delante. El dashboard muestra el rango real.
- **Resample de mercados con sesión:** 2h/3h/4h se construyen desde 1h anclados a UTC. En futuros con sesiones
  cortas (cacao) muchas velas son parciales, igual que las últimas velas de sesión en TradingView, pero los
  cortes horarios pueden no coincidir exactamente con los de TradingView.
- **Montecarlo por permutación:** con retornos compuestos, el capital final es idéntico en todas las
  permutaciones (solo cambian el camino y el drawdown). Para la dispersión del capital final usa bootstrap
  (método por defecto).
- **Omitido del Pine:** Schaff Trend Cycle, colores MACD y Sommi flag/diamond. No intervienen en las señales
  usadas; el Sommi diamond usa `lookahead_on` sobre velas de un timeframe superior.
