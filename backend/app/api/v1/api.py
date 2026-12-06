from fastapi import APIRouter

from app.api.v1.endpoints.auth import router as auth_router
from app.api.v1.endpoints.applications import router as applications_router
from app.api.v1.endpoints.documents import router as documents_router
from app.api.v1.endpoints.admin import router as admin_router
from app.api.v1.endpoints.users import router as users_router
from app.api.v1.endpoints.dashboard import router as dashboard_router

api_router = APIRouter()

api_router.include_router(auth_router, prefix="/auth", tags=["Authentication"])
api_router.include_router(
    applications_router, prefix="/applications", tags=["Applications"]
)
api_router.include_router(
    documents_router, prefix="/documents", tags=["Documents"]
)
api_router.include_router(admin_router, prefix="/admin", tags=["Admin"])
api_router.include_router(users_router, prefix="/users", tags=["Users"])
api_router.include_router(dashboard_router, tags=["Dashboard"])
