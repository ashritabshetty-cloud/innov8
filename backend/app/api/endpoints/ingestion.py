from typing import Any, Dict, List, Optional

from fastapi import APIRouter, Depends, Query
from sqlalchemy.orm import Session

from app.api.deps import get_db
from app.schemas.ingestion import (
    DataSourceRead,
    ElectricityDataRead,
    ElectricityIngestionResponse,
    EnergyMixRead,
    IngestionSyncResponse,
)
from app.services.ingestion.data_ingestion import (
    ensure_data_sources_registered,
    get_electricity_snapshot,
    get_india_coverage_matrix,
    run_ingestion_pipeline,
)

router = APIRouter(prefix="/ingestion", tags=["Real Electricity Data Ingestion"])


@router.get("/sources", response_model=List[DataSourceRead], summary="List external data source sync status")
def list_data_sources(db: Session = Depends(get_db)) -> List[DataSourceRead]:
    rows = ensure_data_sources_registered(db)
    return [DataSourceRead.model_validate(r) for r in rows]


@router.get(
    "/electricity",
    response_model=ElectricityIngestionResponse,
    summary="Fetch real ingested Indian electricity & fuel-mix telemetry",
)
def read_ingested_electricity(
    region: Optional[str] = Query(default=None, description="State name or RLDC zone (e.g. Karnataka, IN-SO)"),
    limit: int = Query(default=100, ge=1, le=500),
    db: Session = Depends(get_db),
) -> ElectricityIngestionResponse:
    snap = get_electricity_snapshot(db, region=region, limit=limit)
    return ElectricityIngestionResponse(
        mode=snap["mode"],
        is_stale=snap["is_stale"],
        stale_reason=snap["stale_reason"],
        last_updated=snap["last_updated"],
        last_updated_ist=snap["last_updated_ist"],
        records=[ElectricityDataRead.model_validate(r) for r in snap["records"]],
        energy_mix=[EnergyMixRead.model_validate(m) for m in snap["energy_mix"]],
        sources=[DataSourceRead.model_validate(s) for s in snap["sources"]],
    )


@router.get("/coverage", summary="Supported Indian states and regional API coverage matrix")
def read_coverage() -> Dict[str, Any]:
    return get_india_coverage_matrix()


@router.post("/sync", response_model=IngestionSyncResponse, summary="Trigger real electricity data ingestion sync")
def trigger_ingestion_sync(
    source: Optional[str] = Query(
        default="ALL",
        description="ALL | electricity_maps | india_energy_atlas | cea_data_gov_in",
    ),
    db: Session = Depends(get_db),
) -> IngestionSyncResponse:
    result = run_ingestion_pipeline(db, source_filter=source)
    return IngestionSyncResponse(**result)
