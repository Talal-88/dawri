"""Login and current-user endpoints."""

from fastapi import APIRouter

from app.api.deps import CurrentUser, SessionDep
from app.schemas.auth import LoginRequest, TokenResponse, UserRead
from app.schemas.errors import ErrorResponse
from app.services import auth as auth_service

router = APIRouter(prefix="/auth", tags=["auth"])


@router.post(
    "/login",
    response_model=TokenResponse,
    summary="Log in with email and password",
    responses={401: {"model": ErrorResponse, "description": "Wrong email or password"}},
)
async def login(body: LoginRequest, session: SessionDep) -> TokenResponse:
    return await auth_service.login(session, body.email, body.password)


@router.get(
    "/me",
    response_model=UserRead,
    summary="The logged-in user",
    responses={401: {"model": ErrorResponse, "description": "Missing or invalid token"}},
)
async def me(user: CurrentUser) -> UserRead:
    return UserRead.model_validate(user)
