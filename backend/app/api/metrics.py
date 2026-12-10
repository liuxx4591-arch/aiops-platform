"""当前主机指标接口。"""

from fastapi import APIRouter, HTTPException

from app.services.prometheus_service import PrometheusQueryError, get_current_metrics

router = APIRouter(prefix="/api/v1/metrics", tags=["metrics"])


@router.get("/current")
async def current_metrics():
    try:
        return await get_current_metrics()
    except PrometheusQueryError as exc:
        raise HTTPException(status_code=502, detail=str(exc)) from exc
