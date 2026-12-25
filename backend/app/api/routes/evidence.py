"""Manutenção autenticada da evidência e consulta de uma versão explícita."""

from typing import Annotated
from uuid import UUID

from fastapi import APIRouter, Depends
from sqlalchemy.orm import Session

from app.api.dependencies.auth import get_current_user, require_permission
from app.core.permissions import Permission
from app.database.session import get_db
from app.models.user import User
from app.schemas.evidence import (
    AccountProvisionSearch,
    Assessment,
    Configuration,
    Division,
    Inquiry,
    Instrument,
    ProvisionRead,
    ProvisionSearchResult,
    Publication,
    Review,
    Version,
)
from app.services import evidence_service, provision_search_service, provision_service

router = APIRouter(prefix="/evidence", tags=["Evidence"])
Database = Annotated[Session, Depends(get_db)]
Manager = Annotated[User, Depends(require_permission(Permission.DOCUMENTS_MANAGE))]


@router.get("/documents/{document_id}/instrument")
def get_instrument(document_id: UUID, db: Database, manager: Manager) -> Instrument:
    return provision_service.get_instrument(db, manager, document_id)


@router.put("/documents/{document_id}/instrument")
def set_instrument(
    document_id: UUID, body: Instrument, db: Database, manager: Manager
) -> Instrument:
    return provision_service.set_instrument(db, manager, document_id, body)


@router.get("/versions/{version_id}/proposals")
def propose(version_id: UUID, db: Database, manager: Manager) -> Division:
    return provision_service.proposals(db, manager, version_id)


@router.get("/versions/{version_id}/provisions")
def list_provisions(version_id: UUID, db: Database, manager: Manager) -> list[ProvisionRead]:
    return provision_service.list_provisions(db, manager, version_id)


@router.post("/versions/{version_id}/provisions", status_code=201)
def register(version_id: UUID, body: Review, db: Database, manager: Manager) -> ProvisionRead:
    return provision_service.review(db, manager, version_id, body)


@router.put("/versions/{version_id}/provisions/{provision_id}")
def review(
    version_id: UUID, provision_id: UUID, body: Review, db: Database, manager: Manager
) -> ProvisionRead:
    return provision_service.review(db, manager, version_id, body, provision_id)


@router.post("/configurations", status_code=201)
def publish(body: Publication, db: Database, manager: Manager) -> Version:
    return evidence_service.publish(db, manager, body)


@router.get("/configurations")
def list_versions(db: Database, manager: Manager) -> list[Version]:
    return evidence_service.versions(db, manager)


@router.get("/configurations/{number}")
def configuration(number: int, db: Database, manager: Manager) -> Configuration:
    return evidence_service.get_configuration(db, manager, number)


@router.post("/configurations/{number}/evaluate")
def evaluate(
    number: int, body: Inquiry, db: Database, user: Annotated[User, Depends(get_current_user)]
) -> Assessment:
    return evidence_service.evaluate(db, user, number, body)


@router.post("/search")
def search(
    body: AccountProvisionSearch, db: Database, user: Annotated[User, Depends(get_current_user)]
) -> ProvisionSearchResult:
    return provision_search_service.search_authenticated(db, user, body)
