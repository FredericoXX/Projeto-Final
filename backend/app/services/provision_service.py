"""Gestão das disposições. A instituição e o autor vêm sempre da sessão."""

from datetime import UTC, datetime
from uuid import UUID

from sqlalchemy import select
from sqlalchemy.orm import Session

from app.core.exceptions import ConflictError, NotFoundError, ValidationError
from app.core.permissions import Permission
from app.models.document import Document
from app.models.document_version import DocumentVersion
from app.models.evidence import Provision
from app.models.user import User
from app.schemas.evidence import Division, Instrument, ProvisionRead, Review
from app.services.authorization_service import revalidate_actor
from app.services.provision_division import divide, file_pages


def manager(db: Session, user: User, *, writing: bool = False) -> User:
    return revalidate_actor(
        db,
        user_id=user.id,
        institution_id=user.institution_id,
        permission=Permission.DOCUMENTS_MANAGE,
        exclusive_institution=writing,
    )


def get_instrument(db: Session, user: User, document_id: UUID) -> Instrument:
    actor = manager(db, user)
    doc = db.scalar(
        select(Document).where(
            Document.institution_id == actor.institution_id, Document.id == document_id
        )
    )
    if not doc or not doc.instrument_type:
        raise NotFoundError("Instrument not found.")
    return Instrument.model_validate(doc)


def set_instrument(db: Session, user: User, document_id: UUID, data: Instrument) -> Instrument:
    actor = manager(db, user, writing=True)
    doc = db.scalar(
        select(Document)
        .where(Document.institution_id == actor.institution_id, Document.id == document_id)
        .with_for_update()
    )
    if not doc:
        raise NotFoundError("Document not found.")
    if doc.instrument_type and doc.instrument_type != data.instrument_type:
        # A convenção de início depende do tipo. Não mudar o sentido de uma confirmação.
        if db.scalar(
            select(Provision.id)
            .where(
                Provision.institution_id == actor.institution_id, Provision.document_id == doc.id
            )
            .limit(1)
        ):
            raise ConflictError("Instrument type is in use.")
    for key, value in data.model_dump().items():
        setattr(doc, key, value)
    db.commit()
    return data


def _source(db: Session, actor: User, version_id: UUID) -> tuple[DocumentVersion, Instrument, str]:
    version = db.scalar(
        select(DocumentVersion)
        .where(
            DocumentVersion.id == version_id, DocumentVersion.institution_id == actor.institution_id
        )
        .with_for_update(read=True)
    )
    if not version:
        raise NotFoundError("Document version not found.")
    doc = db.scalar(
        select(Document)
        .where(Document.id == version.document_id, Document.institution_id == actor.institution_id)
        .with_for_update(read=True)
    )
    if not doc:
        raise NotFoundError("Document not found.")
    if (
        not doc.instrument_type
        or not version.extracted_text
        or version.processing_status != "processed"
    ):
        raise ConflictError("Instrument metadata and a processed version are required.")
    return version, Instrument.model_validate(doc), doc.title


def proposals(db: Session, user: User, version_id: UUID) -> Division:
    actor = manager(db, user)
    source, instrument, title = _source(db, actor, version_id)
    return divide(source.extracted_text or "", instrument.instrument_type, title=title)


def list_provisions(db: Session, user: User, version_id: UUID) -> list[ProvisionRead]:
    actor = manager(db, user)
    _source(db, actor, version_id)
    rows = db.scalars(
        select(Provision)
        .where(Provision.institution_id == actor.institution_id, Provision.version_id == version_id)
        .order_by(Provision.locator, Provision.id)
    )
    return [ProvisionRead.model_validate(row) for row in rows]


def review(
    db: Session, user: User, version_id: UUID, body: Review, provision_id: UUID | None = None
) -> ProvisionRead:
    actor = manager(db, user, writing=True)
    version, instrument, _ = _source(db, actor, version_id)
    source = version.extracted_text or ""
    data = body.data
    if data.source_span[-1][1] > len(source):
        raise ValidationError("Source span outside extracted text.")
    start = data.start(instrument.instrument_type)
    if start and data.effective_until and start > data.effective_until:
        raise ValidationError("Invalid effective interval.")
    allowed = {
        "law": {"article", "paragraph"},
        "regulation": {"article", "paragraph"},
        "notice": {"notice_section"},
        "calendar": {"calendar_row"},
    }
    if data.kind not in allowed[instrument.instrument_type]:
        raise ValidationError("Provision kind does not match instrument.")
    if data.introduced_by:
        parent = db.scalar(
            select(Provision).where(
                Provision.id == data.introduced_by,
                Provision.institution_id == actor.institution_id,
                Provision.version_id == version_id,
            )
        )
        if not parent:
            raise NotFoundError("Introducing provision not found.")
        if (
            parent.introduced_by
            or parent.id == provision_id
            or not data.target_instrument
            or parent.kind != "article"
        ):
            raise ValidationError("Invalid introducing provision or target.")
    if provision_id is None:
        row = Provision(
            institution_id=actor.institution_id,
            version_id=version_id,
            document_id=version.document_id,
        )
        db.add(row)
    else:
        existing = db.scalar(
            select(Provision)
            .where(
                Provision.institution_id == actor.institution_id,
                Provision.version_id == version_id,
                Provision.id == provision_id,
            )
            .with_for_update()
        )
        if not existing:
            raise NotFoundError("Provision not found.")
        if (data.introduced_by or data.kind != "article") and db.scalar(
            select(Provision.id)
            .where(
                Provision.institution_id == actor.institution_id,
                Provision.introduced_by == existing.id,
            )
            .limit(1)
        ):
            raise ConflictError("An introducing article must remain a top-level article.")
        row = existing
    for key, value in data.model_dump().items():
        setattr(row, key, value)
    row.file_pages = file_pages(source, data.source_span)
    row.confirmed_by = actor.id if body.confirm else None
    row.confirmed_at = datetime.now(UTC) if body.confirm else None
    row.evidence_status = "draft"
    if body.confirm:
        row.evidence_status = "unverified" if body.unverified or not start else "verified"
    db.flush()
    result = ProvisionRead.model_validate(row)
    db.commit()
    return result
