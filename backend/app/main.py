from fastapi import FastAPI

from app.api.routes.academic_requests import router as academic_requests_router
from app.api.routes.answering import router as answering_router
from app.api.routes.auth import router as auth_router
from app.api.routes.bootstrap import router as bootstrap_router
from app.api.routes.conversations import router as conversations_router
from app.api.routes.decision import router as decision_router
from app.api.routes.documents import router as documents_router
from app.api.routes.evidence import router as evidence_router
from app.api.routes.health import router as health_router
from app.api.routes.institutions import router as institutions_router
from app.api.routes.public import router as public_router
from app.api.routes.retrieval import router as retrieval_router
from app.api.routes.users import router as users_router
from app.core.config import settings
from app.core.error_handlers import register_error_handlers

app = FastAPI(
    title=settings.app_name,
    version="0.1.0",
)

register_error_handlers(app)

app.include_router(
    health_router,
    prefix="/api/v1",
)

app.include_router(
    institutions_router,
    prefix="/api/v1",
)

app.include_router(
    auth_router,
    prefix="/api/v1",
)

app.include_router(
    users_router,
    prefix="/api/v1",
)

app.include_router(
    conversations_router,
    prefix="/api/v1",
)

app.include_router(
    bootstrap_router,
    prefix="/api/v1",
)

app.include_router(
    documents_router,
    prefix="/api/v1",
)

app.include_router(evidence_router, prefix="/api/v1")

app.include_router(public_router, prefix="/api/v1")

app.include_router(
    retrieval_router,
    prefix="/api/v1",
)

app.include_router(
    answering_router,
    prefix="/api/v1",
)

app.include_router(
    academic_requests_router,
    prefix="/api/v1",
)

# Política de decisão v1.7 — modo experimental, desativado por omissão.
app.include_router(
    decision_router,
    prefix="/api/v1",
)
