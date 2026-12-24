"""Proteção do texto de origem sob os locks do ciclo de vida documental."""

from uuid import UUID

from sqlalchemy import select
from sqlalchemy.orm import Session

from app.core.exceptions import ConflictError
from app.models.evidence import Provision


def ensure_unreferenced(
    db: Session, institution_id: UUID, document_id: UUID, version_id: UUID | None = None
) -> None:
    stmt = select(Provision.id).where(
        Provision.institution_id == institution_id, Provision.document_id == document_id
    )
    if version_id is not None:
        stmt = stmt.where(Provision.version_id == version_id)
    if db.scalar(stmt.limit(1)) is not None:
        raise ConflictError("Source used by the provision registry. Upload a new version.")
