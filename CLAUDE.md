# Reglas del Proyecto: Cipher-B Quant Lab

## Arquitectura y Stack
- **Monorepo:** `/backend` (Python 3.11+, FastAPI, Pandas, NumPy, CCXT, yfinance, PyArrow/Parquet) y `/frontend` (Next.js App Router, TypeScript estricto, Tailwind CSS, Shadcn/UI, Apache ECharts).
- **Fuente de verdad del indicador:** Toda fórmula matemática de Cipher B debe extraerse y verificarse contra `docs/cipher_b.pine`.
- **Entorno Python:** Usar siempre entorno virtual en `/backend/.venv`.

## Reglas Estrictas de Ingeniería Quant (Obligatorias)
1. **Cero Look-Ahead Bias:** Las señales basadas en fractales de 5 velas (`offset = -2` en Pine Script, como divergencias y Gold Dots) solo se confirman al cierre de la vela `t` (2 velas después del pivote `t-2`).
2. **Ejecución realista:** Todas las órdenes de entrada y salida por señal se ejecutan al precio `open` de la vela `t+1`.
3. **Fricción obligatoria:** Todo backtest debe descontar comisiones de exchange (ida y vuelta), slippage y costes de mantenimiento (funding/swap) si la operación supera las 24h.
4. **Caché de datos:** Guardar velas OHLCV descargadas en `/backend/data_cache` en formato `.parquet` para evitar llamadas repetidas a las APIs.
5. **Validación estadística:** Separar siempre los resultados entre In-Sample (70%) y Out-of-Sample (30%) en optimizaciones, y calcular percentiles P5, P50 y P95 en las simulaciones de Montecarlo.
