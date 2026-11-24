from fastapi import APIRouter, HTTPException

from app.jobs import registry
from app.runner import optimize_request
from app.schemas import JobOut, OptimizeRequest
from core.config import MAX_GRID_COMBINATIONS
from services.optimizer import GridSpec, count_combinations

router = APIRouter(tags=["optimize"])


@router.post("/optimize", response_model=JobOut, status_code=202)
def start_optimization(req: OptimizeRequest) -> dict:
    total = count_combinations(GridSpec(**req.grid.model_dump()))
    if total > MAX_GRID_COMBINATIONS:
        raise HTTPException(422, f"{total} combinaciones superan el máximo ({MAX_GRID_COMBINATIONS})")
    job = registry.submit(lambda progress, cancelled: optimize_request(req, progress, cancelled))
    job.total = total
    return job.to_dict(include_result=False)


@router.get("/optimize/{job_id}", response_model=JobOut)
def get_job(job_id: str) -> dict:
    job = registry.get(job_id)
    if not job:
        raise HTTPException(404, "Job no encontrado")
    return job.to_dict(include_result=job.status == "done")


@router.delete("/optimize/{job_id}", response_model=JobOut)
def cancel_job(job_id: str) -> dict:
    job = registry.cancel(job_id)
    if not job:
        raise HTTPException(404, "Job no encontrado")
    return job.to_dict(include_result=False)
