"""Sessões públicas de uma única instituição, fixada na configuração do servidor."""

import hashlib
import logging
import secrets
from datetime import UTC, datetime, timedelta
from uuid import UUID

from sqlalchemy import delete, select
from sqlalchemy.orm import Session

from app.core.config import settings
from app.core.exceptions import AuthenticationError, ServiceUnavailableError
from app.models.institution import Institution
from app.models.public_access import PublicSession
from app.schemas.public import PublicSessionRead
from app.services.access_context import PublicAccess

logger = logging.getLogger(__name__)

UNAVAILABLE_MESSAGE = "Public access is not available."
INVALID_SESSION_MESSAGE = "Invalid public session."


def _hash(token: str) -> str:
    return hashlib.sha256(token.encode()).hexdigest()


def _institution(db: Session) -> Institution:
    """Instituição configurada e ativa. Qualquer falha desativa o acesso público."""
    configured = (settings.public_institution_id or "").strip()
    try:
        institution_id = UUID(configured)
    except ValueError:
        institution_id = None
    institution = (
        db.scalar(
            select(Institution)
            .where(Institution.id == institution_id, Institution.is_active.is_(True))
            .with_for_update(read=True)
        )
        if institution_id
        else None
    )
    if institution is None:
        # O valor configurado não é registado: basta saber que falta ou é inválido.
        logger.warning(
            "Public access refused: ground=%s",
            "institution_unavailable" if configured else "not_configured",
        )
        raise ServiceUnavailableError(UNAVAILABLE_MESSAGE)
    return institution


def open_session(db: Session) -> PublicSessionRead:
    institution = _institution(db)
    now = datetime.now(UTC)
    db.execute(
        delete(PublicSession).where(
            PublicSession.institution_id == institution.id, PublicSession.expires_at <= now
        )
    )
    token = secrets.token_urlsafe(32)
    expires_at = now + timedelta(minutes=settings.public_session_minutes)
    db.add(
        PublicSession(
            institution_id=institution.id,
            token_hash=_hash(token),
            created_at=now,
            expires_at=expires_at,
        )
    )
    db.commit()
    return PublicSessionRead(token=token, expires_at=expires_at)


def resolve(db: Session, token: str | None) -> tuple[Institution, PublicAccess]:
    """Sessão em falta, inventada, expirada ou de outra instituição: a mesma recusa."""
    institution = _institution(db)
    found = token and db.scalar(
        select(PublicSession.id).where(
            PublicSession.token_hash == _hash(token),
            PublicSession.institution_id == institution.id,
            PublicSession.expires_at > datetime.now(UTC),
        )
    )
    if not found:
        logger.warning("Public access refused: ground=invalid_session")
        raise AuthenticationError(INVALID_SESSION_MESSAGE)
    return institution, PublicAccess(institution.id)
