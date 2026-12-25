"""Consulta sem conta, limitada às disposições públicas da instituição configurada."""

from typing import Annotated

from fastapi import APIRouter, Depends, Header, Response
from sqlalchemy.orm import Session

from app.database.session import get_db
from app.schemas.evidence import ProvisionSearch, ProvisionSearchResult
from app.schemas.public import PublicSessionRead
from app.services import provision_search_service, public_session_service

router = APIRouter(prefix="/public", tags=["Public access"])
Database = Annotated[Session, Depends(get_db)]


@router.post("/sessions", status_code=201)
def open_session(db: Database, response: Response) -> PublicSessionRead:
    response.headers["Cache-Control"] = "no-store"
    return public_session_service.open_session(db)


@router.post("/search")
def search(
    body: ProvisionSearch,
    db: Database,
    response: Response,
    x_public_session: Annotated[str | None, Header()] = None,
) -> ProvisionSearchResult:
    response.headers["Cache-Control"] = "no-store"
    return provision_search_service.search_public(db, x_public_session, body)
