"""Version 1 API router."""

from fastapi import APIRouter

from app.api.v1 import admin, auth, customers, health, staff

api_router = APIRouter(prefix="/api/v1")
api_router.include_router(health.router)
api_router.include_router(auth.router)
api_router.include_router(customers.router)
api_router.include_router(staff.router)
api_router.include_router(admin.router)
