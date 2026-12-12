"""Admin analytics and reports. Ranges are service days in the branch's time zone."""

from datetime import date

from fastapi import APIRouter, Query, Response

from app.api.deps import AdminUser, SessionDep
from app.schemas.analytics import AnalyticsSummary, Heatmap, StaffStats
from app.schemas.errors import ErrorResponse, ResponsesDoc
from app.services import analytics

router = APIRouter(prefix="/admin", tags=["analytics"])

ERRORS: ResponsesDoc = {
    400: {"model": ErrorResponse, "description": "Invalid date range"},
    401: {"model": ErrorResponse, "description": "Not logged in"},
    403: {"model": ErrorResponse, "description": "Not an admin"},
    404: {"model": ErrorResponse, "description": "Branch not found"},
}

FROM = Query(default=None, alias="from", description="First day (default: 6 days before `to`)")
TO = Query(default=None, alias="to", description="Last day, inclusive (default: today)")


@router.get("/analytics/summary", response_model=AnalyticsSummary, responses=ERRORS)
async def summary(
    session: SessionDep,
    _: AdminUser,
    branch_id: int,
    date_from: date | None = FROM,
    date_to: date | None = TO,
) -> AnalyticsSummary:
    return await analytics.summary(session, branch_id, date_from, date_to)


@router.get("/analytics/heatmap", response_model=Heatmap, responses=ERRORS)
async def heatmap(
    session: SessionDep,
    _: AdminUser,
    branch_id: int,
    date_from: date | None = FROM,
    date_to: date | None = TO,
) -> Heatmap:
    return await analytics.heatmap(session, branch_id, date_from, date_to)


@router.get("/analytics/staff", response_model=list[StaffStats], responses=ERRORS)
async def staff(
    session: SessionDep,
    _: AdminUser,
    branch_id: int,
    date_from: date | None = FROM,
    date_to: date | None = TO,
) -> list[StaffStats]:
    return await analytics.staff(session, branch_id, date_from, date_to)


@router.get(
    "/reports/daily.csv",
    response_class=Response,
    responses={**ERRORS, 200: {"content": {"text/csv": {}}, "description": "CSV file"}},
)
async def daily_csv(session: SessionDep, _: AdminUser, branch_id: int, day: date) -> Response:
    branch, content = await analytics.daily_csv(session, branch_id, day)
    filename = f"dawri-{branch.slug}-{day.isoformat()}.csv"
    return Response(
        content=content.encode("utf-8"),
        media_type="text/csv; charset=utf-8",
        headers={"Content-Disposition": f'attachment; filename="{filename}"'},
    )
