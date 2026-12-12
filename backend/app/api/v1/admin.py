"""Admin endpoints: branches, services, counters, staff accounts, QR codes and the audit log."""

import io

import segno
from fastapi import APIRouter, Query, Response, status

from app.api.deps import AdminUser, SessionDep
from app.repositories import admin as admin_repo
from app.schemas.admin import (
    AuditEntry,
    AuditPage,
    BranchAdmin,
    BranchCreate,
    BranchStatusUpdate,
    BranchUpdate,
    CounterAdmin,
    CounterCreate,
    CounterUpdate,
    ServiceAdmin,
    ServiceCreate,
    ServiceUpdate,
    UserAdmin,
    UserCreate,
    UserUpdate,
)
from app.schemas.errors import ErrorResponse, ResponsesDoc
from app.services import admin

router = APIRouter(prefix="/admin", tags=["admin"])

ERRORS: ResponsesDoc = {
    401: {"model": ErrorResponse, "description": "Not logged in"},
    403: {"model": ErrorResponse, "description": "Not an admin"},
    404: {"model": ErrorResponse, "description": "Not found"},
    409: {"model": ErrorResponse, "description": "Duplicate name or not allowed"},
}


# ---- Branches ----


@router.get("/branches", response_model=list[BranchAdmin], responses=ERRORS)
async def list_branches(session: SessionDep, _: AdminUser) -> list[BranchAdmin]:
    return [admin.branch_admin(b) for b in await admin_repo.list_branches(session)]


@router.post(
    "/branches",
    response_model=BranchAdmin,
    status_code=status.HTTP_201_CREATED,
    summary="Create a branch (starts closed)",
    responses=ERRORS,
)
async def create_branch(body: BranchCreate, session: SessionDep, user: AdminUser) -> BranchAdmin:
    return admin.branch_admin(await admin.create_branch(session, user, body))


@router.patch("/branches/{branch_id}", response_model=BranchAdmin, responses=ERRORS)
async def update_branch(
    branch_id: int, body: BranchUpdate, session: SessionDep, user: AdminUser
) -> BranchAdmin:
    return admin.branch_admin(await admin.update_branch(session, user, branch_id, body))


@router.post(
    "/branches/{branch_id}/status",
    response_model=BranchAdmin,
    summary="Open, pause or close the branch's queues",
    responses=ERRORS,
)
async def set_branch_status(
    branch_id: int, body: BranchStatusUpdate, session: SessionDep, user: AdminUser
) -> BranchAdmin:
    branch = await admin.set_branch_status(session, user, branch_id, body.status)
    return admin.branch_admin(branch)


@router.get(
    "/branches/{branch_id}/qr.{fmt}",
    summary="QR code of the branch's join link (png or svg)",
    responses={
        **ERRORS,
        200: {"content": {"image/png": {}, "image/svg+xml": {}}, "description": "QR code"},
    },
    response_class=Response,
)
async def branch_qr(
    branch_id: int,
    session: SessionDep,
    _: AdminUser,
    fmt: str,
    scale: int = Query(default=10, ge=2, le=40, description="Pixels per module (PNG)"),
) -> Response:
    if fmt not in ("png", "svg"):
        return Response(status_code=status.HTTP_404_NOT_FOUND)
    branch = await admin.get_branch(session, branch_id)
    # Error correction "M" survives a scratched or partly covered print.
    qr = segno.make(admin.join_url(branch), error="m")
    buffer = io.BytesIO()
    if fmt == "png":
        qr.save(buffer, kind="png", scale=scale, border=4)
        media_type = "image/png"
    else:
        qr.save(buffer, kind="svg", scale=scale, border=4, xmldecl=False)
        media_type = "image/svg+xml"
    return Response(
        buffer.getvalue(),
        media_type=media_type,
        headers={
            "Content-Disposition": f'inline; filename="dawri-{branch.slug}.{fmt}"',
            "Cache-Control": "private, max-age=300",
        },
    )


# ---- Services ----


@router.get("/branches/{branch_id}/services", response_model=list[ServiceAdmin], responses=ERRORS)
async def list_services(branch_id: int, session: SessionDep, _: AdminUser) -> list[ServiceAdmin]:
    await admin.get_branch(session, branch_id)
    services = await admin_repo.list_services(session, branch_id)
    return [ServiceAdmin.model_validate(s) for s in services]


@router.post(
    "/branches/{branch_id}/services",
    response_model=ServiceAdmin,
    status_code=status.HTTP_201_CREATED,
    responses=ERRORS,
)
async def create_service(
    branch_id: int, body: ServiceCreate, session: SessionDep, user: AdminUser
) -> ServiceAdmin:
    return ServiceAdmin.model_validate(await admin.create_service(session, user, branch_id, body))


@router.patch("/services/{service_id}", response_model=ServiceAdmin, responses=ERRORS)
async def update_service(
    service_id: int, body: ServiceUpdate, session: SessionDep, user: AdminUser
) -> ServiceAdmin:
    return ServiceAdmin.model_validate(await admin.update_service(session, user, service_id, body))


# ---- Counters ----


@router.get("/branches/{branch_id}/counters", response_model=list[CounterAdmin], responses=ERRORS)
async def list_counters(branch_id: int, session: SessionDep, _: AdminUser) -> list[CounterAdmin]:
    await admin.get_branch(session, branch_id)
    counters = await admin_repo.list_counters(session, branch_id)
    return [CounterAdmin.model_validate(c) for c in counters]


@router.post(
    "/branches/{branch_id}/counters",
    response_model=CounterAdmin,
    status_code=status.HTTP_201_CREATED,
    responses=ERRORS,
)
async def create_counter(
    branch_id: int, body: CounterCreate, session: SessionDep, user: AdminUser
) -> CounterAdmin:
    return CounterAdmin.model_validate(await admin.create_counter(session, user, branch_id, body))


@router.patch("/counters/{counter_id}", response_model=CounterAdmin, responses=ERRORS)
async def update_counter(
    counter_id: int, body: CounterUpdate, session: SessionDep, user: AdminUser
) -> CounterAdmin:
    return CounterAdmin.model_validate(await admin.update_counter(session, user, counter_id, body))


# ---- Users ----


@router.get("/users", response_model=list[UserAdmin], responses=ERRORS)
async def list_users(
    session: SessionDep, _: AdminUser, branch_id: int | None = None
) -> list[UserAdmin]:
    return [UserAdmin.model_validate(u) for u in await admin_repo.list_users(session, branch_id)]


@router.post(
    "/users", response_model=UserAdmin, status_code=status.HTTP_201_CREATED, responses=ERRORS
)
async def create_user(body: UserCreate, session: SessionDep, user: AdminUser) -> UserAdmin:
    return UserAdmin.model_validate(await admin.create_user(session, user, body))


@router.patch("/users/{user_id}", response_model=UserAdmin, responses=ERRORS)
async def update_user(
    user_id: int, body: UserUpdate, session: SessionDep, user: AdminUser
) -> UserAdmin:
    return UserAdmin.model_validate(await admin.update_user(session, user, user_id, body))


# ---- Audit log ----


@router.get("/audit-logs", response_model=AuditPage, responses=ERRORS)
async def audit_logs(
    session: SessionDep,
    _: AdminUser,
    branch_id: int | None = None,
    action: str | None = Query(default=None, max_length=40),
    before_id: int | None = Query(default=None, description="Return entries older than this id"),
    limit: int = Query(default=50, ge=1, le=200),
) -> AuditPage:
    rows = await admin_repo.audit_page(
        session, branch_id=branch_id, action=action, before_id=before_id, limit=limit + 1
    )
    page = rows[:limit]
    return AuditPage(
        items=[
            AuditEntry(
                id=entry.id,
                created_at=entry.created_at,
                action=entry.action,
                actor_user_id=entry.actor_user_id,
                actor_name=actor_name,
                branch_id=entry.branch_id,
                ticket_id=entry.ticket_id,
                payload=entry.payload,
            )
            for entry, actor_name in page
        ],
        next_before_id=page[-1][0].id if len(rows) > limit else None,
    )
