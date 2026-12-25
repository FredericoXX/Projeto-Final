"""Quem consulta a evidência: o público ou uma conta autenticada.

O público nunca é representado pela ausência de papel. Em C13, ``None`` dá
acesso a todos os documentos sem restrição, que são internos à instituição.
"""

from dataclasses import dataclass
from uuid import UUID

from sqlalchemy import ColumnElement, and_, func

from app.documents.retrievability import role_authorized_sql
from app.models.document import Document
from app.schemas.evidence import PublishedProvision


@dataclass(frozen=True)
class AuthenticatedAccess:
    institution_id: UUID
    role: str

    def document_filter(self) -> ColumnElement[bool]:
        return role_authorized_sql(self.role)

    def permits(self, item: PublishedProvision) -> bool:
        return not item.access_roles or self.role in item.access_roles


@dataclass(frozen=True)
class PublicAccess:
    institution_id: UUID

    def document_filter(self) -> ColumnElement[bool]:
        return and_(Document.is_public.is_(True), func.cardinality(Document.access_roles) == 0)

    def permits(self, item: PublishedProvision) -> bool:
        return item.is_public and not item.access_roles


type AccessContext = AuthenticatedAccess | PublicAccess
