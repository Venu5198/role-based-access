"""
app/presentation/api/router.py — Aggregates all API version routers.
"""
from fastapi import APIRouter

from app.presentation.api.v1.auth import router as auth_router
from app.presentation.api.v1.students import router as students_router
from app.presentation.api.v1.overrides import router as overrides_router

api_router = APIRouter()
api_router.include_router(auth_router)
api_router.include_router(students_router)
api_router.include_router(overrides_router)
