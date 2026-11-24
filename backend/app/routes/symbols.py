from fastapi import APIRouter, Query

from app.schemas import ResolvedOut
from services.ticker_normalizer import resolve

router = APIRouter(tags=["symbols"])


@router.get("/symbols/resolve", response_model=ResolvedOut)
def resolve_symbol(ticker: str = Query(..., examples=["BINANCE:BTCUSDT", "ICEUS:CC1!"])) -> dict:
    """Previsualiza a qué proveedor y símbolo se enruta un ticker de TradingView (sin red)."""
    return resolve(ticker).to_dict()
