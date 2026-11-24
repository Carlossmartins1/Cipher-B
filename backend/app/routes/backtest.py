from fastapi import APIRouter

from app.runner import run_backtest_request
from app.schemas import BacktestRequest, BacktestResponse

router = APIRouter(tags=["backtest"])


@router.post("/backtest", response_model=BacktestResponse)
def backtest(req: BacktestRequest) -> dict:
    """Backtest (completo + IS 70% / OOS 30%) y Montecarlo en una sola llamada."""
    return run_backtest_request(req)
