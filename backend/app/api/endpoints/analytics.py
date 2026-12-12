from datetime import date, timedelta
from typing import Any, Dict, List, Optional

from fastapi import APIRouter, Depends, HTTPException, Query
from fastapi.responses import Response
from sqlalchemy.orm import Session

from app.api.deps import get_db
from app.schemas.analytics import AnalyticsOverview
from app.schemas.common import AuditLogRead
from app.services.analytics_service import get_analytics_overview, list_audit_logs
from app.services.analytics_report_service import build_analytics_report, generate_report_csv, generate_report_pdf

router = APIRouter(prefix="/analytics", tags=["Analytics & Audit"])


@router.get("/overview", response_model=AnalyticsOverview, summary="Fleet-wide carbon and compute KPIs")
def read_overview(db: Session = Depends(get_db)) -> AnalyticsOverview:
    return get_analytics_overview(db)


@router.get("/audit-logs", response_model=List[AuditLogRead], summary="Recent platform audit log entries")
def read_audit_logs(
    limit: int = Query(default=50, ge=1, le=200),
    db: Session = Depends(get_db),
) -> List[AuditLogRead]:
    return list_audit_logs(db, limit=limit)


def _get_report(db: Session, start_date: Optional[date], end_date: Optional[date], grid_zone: str, workload_type: str, workload_status: str) -> Dict[str, Any]:
    end = end_date or date.today()
    start = start_date or end - timedelta(days=29)
    try:
        return build_analytics_report(db, start, end, grid_zone, workload_type, workload_status)
    except ValueError as exc:
        raise HTTPException(status_code=422, detail=str(exc)) from exc


@router.get("/report", summary="Filtered measured, workload, and simulation analytics")
def read_analytics_report(
    start_date: Optional[date] = Query(default=None),
    end_date: Optional[date] = Query(default=None),
    grid_zone: str = Query(default="ALL"),
    workload_type: str = Query(default="ALL"),
    workload_status: str = Query(default="ALL"),
    db: Session = Depends(get_db),
) -> Dict[str, Any]:
    return _get_report(db, start_date, end_date, grid_zone, workload_type, workload_status)


@router.get("/report.csv", summary="Download filtered analytics CSV")
def download_analytics_csv(
    start_date: Optional[date] = Query(default=None), end_date: Optional[date] = Query(default=None),
    grid_zone: str = Query(default="ALL"), workload_type: str = Query(default="ALL"),
    workload_status: str = Query(default="ALL"),
    db: Session = Depends(get_db),
) -> Response:
    report = _get_report(db, start_date, end_date, grid_zone, workload_type, workload_status)
    filename = f"greensched-analytics-{report['filters']['start_date']}-to-{report['filters']['end_date']}.csv"
    return Response(generate_report_csv(report), media_type="text/csv; charset=utf-8", headers={"Content-Disposition": f'attachment; filename="{filename}"'})


@router.get("/report.pdf", summary="Download filtered analytics PDF")
def download_analytics_pdf(
    start_date: Optional[date] = Query(default=None), end_date: Optional[date] = Query(default=None),
    grid_zone: str = Query(default="ALL"), workload_type: str = Query(default="ALL"),
    workload_status: str = Query(default="ALL"),
    db: Session = Depends(get_db),
) -> Response:
    report = _get_report(db, start_date, end_date, grid_zone, workload_type, workload_status)
    filename = f"greensched-analytics-{report['filters']['start_date']}-to-{report['filters']['end_date']}.pdf"
    return Response(generate_report_pdf(report), media_type="application/pdf", headers={"Content-Disposition": f'attachment; filename="{filename}"'})
