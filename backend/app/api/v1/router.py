"""Version 1 API router."""

from fastapi import APIRouter

from app.api.v1 import admin, analytics, auth, customers, health, push, staff

api_router = APIRouter(prefix="/api/v1")
api_router.include_router(health.router)
api_router.include_router(auth.router)
api_router.include_router(customers.router)
api_router.include_router(push.router)
api_router.include_router(staff.router)
api_router.include_router(admin.router)
api_router.include_router(analytics.router)
