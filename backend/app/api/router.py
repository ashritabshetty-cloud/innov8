from fastapi import APIRouter

from app.api.endpoints import (
    analytics,
    datacenters,
    forecasts,
    grid,
    health,
    ingestion,
    intelligent_scheduler,
    predictions,
    simulations,
    workloads,
)

api_router = APIRouter()
api_router.include_router(health.router)
api_router.include_router(datacenters.router)
api_router.include_router(grid.router)
api_router.include_router(forecasts.router)
api_router.include_router(predictions.router)
api_router.include_router(intelligent_scheduler.router)
api_router.include_router(workloads.router)
api_router.include_router(simulations.router)
api_router.include_router(analytics.router)
api_router.include_router(ingestion.router)
