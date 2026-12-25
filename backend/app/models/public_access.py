"""Sessões públicas e registo interno de recusas de acesso."""

from datetime import datetime
from uuid import UUID, uuid4

from sqlalchemy import CheckConstraint, DateTime, ForeignKey, ForeignKeyConstraint, func
from sqlalchemy.orm import Mapped, mapped_column

from app.database.base import Base


class PublicSession(Base):
    """Sessão sem conta. Guarda apenas o resumo do código entregue ao cliente."""

    __tablename__ = "public_sessions"
    __table_args__ = (CheckConstraint("expires_at > created_at"),)

    id: Mapped[UUID] = mapped_column(primary_key=True, default=uuid4)
    institution_id: Mapped[UUID] = mapped_column(ForeignKey("institutions.id"), index=True)
    token_hash: Mapped[str] = mapped_column(unique=True)
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True))
    expires_at: Mapped[datetime] = mapped_column(DateTime(timezone=True))


class AccessRefusal(Base):
    """Recusa efetiva de um pedido identificado, sem indicar o recurso vedado."""

    __tablename__ = "access_refusals"
    __table_args__ = (
        ForeignKeyConstraint(["user_id", "institution_id"], ["users.id", "users.institution_id"]),
    )

    id: Mapped[UUID] = mapped_column(primary_key=True, default=uuid4)
    institution_id: Mapped[UUID] = mapped_column(ForeignKey("institutions.id"), index=True)
    user_id: Mapped[UUID]
    # Papel à data da recusa: pode mudar depois na conta.
    role: Mapped[str]
    operation: Mapped[str]
    ground: Mapped[str]
    created_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), server_default=func.now()
    )
