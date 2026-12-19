from typing import Literal

from fastapi import APIRouter, Depends, Query
from fastapi.responses import StreamingResponse
from sqlalchemy.orm import Session

from app.core.database import get_db
from app.core.deps import ADMIN_ROLES, require_roles
from app.modules.auth.models import User
from app.modules.reports import service
from app.modules.reports.schemas import (
    DashboardSummaryResponse,
    MachineDashboardItem,
    PublicReportResponse,
    ReportShareCreate,
    ReportShareOut,
    VillageDueDashboardItem,
)

router = APIRouter(tags=["Reports & Dashboard"])


@router.get("/dashboard/summary", response_model=DashboardSummaryResponse)
def dashboard_summary(
    period: Literal["today", "week", "season"] = Query(default="today"),
    _user: User = Depends(require_roles(*ADMIN_ROLES)),
    db: Session = Depends(get_db),
) -> DashboardSummaryResponse:
    return service.get_dashboard_summary(db, period=period)


@router.get("/dashboard/machines", response_model=list[MachineDashboardItem])
def dashboard_machines(
    _user: User = Depends(require_roles(*ADMIN_ROLES)),
    db: Session = Depends(get_db),
) -> list[MachineDashboardItem]:
    return service.get_dashboard_machines(db)


@router.get("/dashboard/dues-by-village", response_model=list[VillageDueDashboardItem])
def dashboard_dues_by_village(
    _user: User = Depends(require_roles(*ADMIN_ROLES)),
    db: Session = Depends(get_db),
) -> list[VillageDueDashboardItem]:
    return service.get_dashboard_dues_by_village(db)


@router.post("/reports/share", response_model=ReportShareOut)
def share_report(
    payload: ReportShareCreate,
    _user: User = Depends(require_roles(*ADMIN_ROLES)),
    db: Session = Depends(get_db),
) -> ReportShareOut:
    share = service.create_report_share(db, payload.scope, payload.expires_in_hours)
    return ReportShareOut(token=share.token, scope=share.scope, expires_at=share.expires_at)


@router.get("/public/reports/{token}", response_model=PublicReportResponse)
def public_report(token: str, db: Session = Depends(get_db)) -> PublicReportResponse:
    return service.get_public_report(db, token)


@router.get("/exports/{dataset}.csv")
def export_csv(
    dataset: str,
    _user: User = Depends(require_roles(*ADMIN_ROLES)),
    db: Session = Depends(get_db),
) -> StreamingResponse:
    content = service.export_dataset_csv(db, dataset)
    return StreamingResponse(
        iter([content]),
        media_type="text/csv",
        headers={"Content-Disposition": f'attachment; filename="{dataset}.csv"'},
    )
