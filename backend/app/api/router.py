from fastapi import APIRouter, Depends

from app.api.routes.assets import router as assets_router
from app.api.routes.backup import router as backup_router
from app.api.routes.career_vault import router as career_vault_router
from app.api.routes.cover_letters import router as cover_letters_router
from app.api.routes.documents import router as documents_router
from app.api.routes.events import router as events_router
from app.api.routes.exports import router as exports_router
from app.api.routes.health import router as health_router
from app.api.routes.mcp_diagnostics import router as mcp_router
from app.api.routes.projects import router as projects_router
from app.api.routes.resumes import router as resumes_router
from app.api.routes.settings import router as settings_router
from app.api.routes.templates import router as templates_router
from app.core.security import require_ipc_auth

api_router = APIRouter(prefix="/api", dependencies=[Depends(require_ipc_auth)])
api_router.include_router(health_router)
api_router.include_router(mcp_router)
api_router.include_router(events_router)
api_router.include_router(documents_router)
api_router.include_router(career_vault_router)
api_router.include_router(projects_router)
api_router.include_router(resumes_router)
api_router.include_router(templates_router)
api_router.include_router(assets_router)
api_router.include_router(exports_router)
api_router.include_router(cover_letters_router)
api_router.include_router(backup_router)
api_router.include_router(settings_router)
