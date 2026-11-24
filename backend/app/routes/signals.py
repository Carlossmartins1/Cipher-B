from datetime import date

from fastapi import APIRouter, Query

from app.runner import signals_request
from app.schemas import SignalsResponse, Timeframe

router = APIRouter(tags=["signals"])


@router.get("/signals", response_model=SignalsResponse)
def signals(ticker: str, tf: Timeframe = "4h", start: date | None = None, end: date | None = None,
            limit: int = Query(300, ge=1, le=5000)) -> dict:
    """Señales de Cipher B en la vela de CONFIRMACIÓN (para cotejar con TradingView;
    TradingView dibuja divergencias y punto dorado en `pivot_time`, 2 velas antes)."""
    return signals_request(ticker, tf, start, end, limit)
