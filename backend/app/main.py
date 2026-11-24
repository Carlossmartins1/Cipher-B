"""API FastAPI de Cipher-B Quant Lab.

Arranque: ``uvicorn app.main:app --reload --port 8000`` desde ``/backend``.
"""

import logging

from fastapi import FastAPI, Request
from fastapi.middleware.cors import CORSMiddleware
from fastapi.responses import JSONResponse

from app.routes import assets, backtest, optimize, signals, symbols
from services.data_loader import DataError
from services.ticker_normalizer import TickerError

logging.basicConfig(level=logging.INFO)

app = FastAPI(title="Cipher-B Quant Lab", version="0.1.0")
app.add_middleware(
    CORSMiddleware,
    allow_origins=["http://localhost:3000", "http://127.0.0.1:3000"],
    allow_methods=["*"],
    allow_headers=["*"],
)


@app.exception_handler(TickerError)
def ticker_error(_: Request, exc: TickerError):
    return JSONResponse(status_code=422, content={"detail": str(exc), "suggestions": exc.suggestions})


@app.exception_handler(DataError)
def data_error(_: Request, exc: DataError):
    return JSONResponse(status_code=502, content={"detail": str(exc)})


@app.exception_handler(ValueError)
def value_error(_: Request, exc: ValueError):
    return JSONResponse(status_code=422, content={"detail": str(exc)})


@app.get("/api/health", tags=["health"])
def health() -> dict:
    return {"status": "ok"}


for module in (assets, symbols, backtest, signals, optimize):
    app.include_router(module.router, prefix="/api")
