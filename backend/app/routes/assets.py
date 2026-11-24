from fastapi import APIRouter

from app.schemas import AssetsResponse
from core.assets import FAVORITES
from core.config import TIMEFRAMES
from services.strategy import LONG_TRIGGERS, SHORT_TRIGGERS
from services.ticker_normalizer import resolve

router = APIRouter(tags=["assets"])


@router.get("/assets", response_model=AssetsResponse)
def list_assets() -> dict:
    return {
        "favorites": [{**fav, "resolved": resolve(fav["ticker"]).to_dict()} for fav in FAVORITES],
        "timeframes": list(TIMEFRAMES),
        "long_triggers": list(LONG_TRIGGERS),
        "short_triggers": list(SHORT_TRIGGERS),
    }
