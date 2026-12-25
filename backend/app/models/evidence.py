"""Registo de disposições e versões institucionais da evidência."""

from datetime import date, datetime
from typing import Any
from uuid import UUID, uuid4

from sqlalchemy import (
    CheckConstraint,
    Computed,
    DateTime,
    ForeignKey,
    ForeignKeyConstraint,
    Index,
    UniqueConstraint,
    func,
)
from sqlalchemy.dialects.postgresql import JSONB, TSVECTOR
from sqlalchemy.orm import Mapped, mapped_column

from app.database.base import Base
from app.models.document_chunk import SEARCH_VECTOR_SQL


def _reference(field: str, table: str = "provisions") -> ForeignKeyConstraint:
    return ForeignKeyConstraint(
        [field, "institution_id"], [f"{table}.id", f"{table}.institution_id"]
    )


class Provision(Base):
    __tablename__ = "provisions"
    __table_args__ = (
        UniqueConstraint("id", "institution_id"),
        ForeignKeyConstraint(
            ["version_id", "document_id", "institution_id"],
            [
                "document_versions.id",
                "document_versions.document_id",
                "document_versions.institution_id",
            ],
        ),
        _reference("confirmed_by", "users"),
        _reference("introduced_by"),
        CheckConstraint("introduced_by IS NULL OR introduced_by <> id"),
        CheckConstraint("effective_until >= effective_from"),
        CheckConstraint(
            "(evidence_status = 'draft' AND confirmed_by IS NULL AND confirmed_at IS NULL)"
            " OR (evidence_status IN ('verified','unverified') AND confirmed_by IS NOT NULL"
            " AND confirmed_at IS NOT NULL)"
        ),
    )

    id: Mapped[UUID] = mapped_column(primary_key=True, default=uuid4)
    institution_id: Mapped[UUID] = mapped_column(index=True)
    document_id: Mapped[UUID] = mapped_column(index=True)
    version_id: Mapped[UUID] = mapped_column(index=True)
    locator: Mapped[str]
    kind: Mapped[str]
    text: Mapped[str]
    source_span: Mapped[list[list[int]]] = mapped_column(JSONB)
    file_pages: Mapped[list[int]] = mapped_column(JSONB)
    printed_pages: Mapped[list[int]] = mapped_column(JSONB)
    target_instrument: Mapped[str | None]
    introduced_by: Mapped[UUID | None]
    scope: Mapped[dict[str, str]] = mapped_column(JSONB)
    published_on: Mapped[date | None]
    signed_on: Mapped[date | None]
    observed_on: Mapped[date | None]
    effective_from: Mapped[date | None]
    effective_until: Mapped[date | None]
    evidence_status: Mapped[str]
    confirmed_by: Mapped[UUID | None]
    confirmed_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True))


class EvidenceConfiguration(Base):
    """Fotografia das disposições e dos documentos à data de publicação."""

    __tablename__ = "evidence_configurations"
    __table_args__ = (
        UniqueConstraint("id", "institution_id"),
        UniqueConstraint("institution_id", "version"),
        _reference("published_by", "users"),
        CheckConstraint("version > 0 AND max_alternatives > 0"),
    )

    id: Mapped[UUID] = mapped_column(primary_key=True, default=uuid4)
    institution_id: Mapped[UUID] = mapped_column(ForeignKey("institutions.id"))
    version: Mapped[int]
    published_by: Mapped[UUID]
    published_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), server_default=func.now()
    )
    material_facts: Mapped[list[str]] = mapped_column(JSONB)
    max_alternatives: Mapped[int]
    provisions: Mapped[list[dict[str, Any]]] = mapped_column(JSONB)
    # Vazios nas versões anteriores ao diagnóstico, que fica indisponível para elas.
    procedures: Mapped[list[dict[str, Any]]] = mapped_column(JSONB, server_default="[]")
    restricted_subjects: Mapped[list[dict[str, Any]]] = mapped_column(JSONB, server_default="[]")


class ProvisionFragment(Base):
    """Texto confirmado preparado para pesquisa, criado com a publicação.

    ``position`` percorre toda a configuração e torna a ordenação dos empates
    igual quando a mesma seleção volta a ser publicada.
    """

    __tablename__ = "provision_fragments"
    __table_args__ = (
        UniqueConstraint("configuration_id", "position"),
        _reference("configuration_id", "evidence_configurations"),
        _reference("provision_id"),
        Index("ix_provision_fragments_search_vector", "search_vector", postgresql_using="gin"),
    )

    id: Mapped[UUID] = mapped_column(primary_key=True, default=uuid4)
    institution_id: Mapped[UUID]
    configuration_id: Mapped[UUID]
    provision_id: Mapped[UUID]
    position: Mapped[int]
    title: Mapped[str]
    locator: Mapped[str]
    language: Mapped[str]
    content: Mapped[str]
    normalized_content: Mapped[str]
    search_vector: Mapped[str | None] = mapped_column(
        TSVECTOR, Computed(SEARCH_VECTOR_SQL, persisted=True)
    )


class ProvisionRelation(Base):
    __tablename__ = "provision_relations"
    __table_args__ = (
        _reference("configuration_id", "evidence_configurations"),
        _reference("from_provision"),
        _reference("to_provision"),
        _reference("stated_in"),
        _reference("prevails"),
        CheckConstraint("relation_type IN ('amends','replaces','refers_to')"),
        CheckConstraint("(to_provision IS NULL) <> (external_instrument IS NULL)"),
        CheckConstraint("from_provision <> to_provision"),
        CheckConstraint(
            "status = 'unverified' OR (status = 'documented' AND stated_in IS NOT NULL)"
        ),
    )

    id: Mapped[UUID] = mapped_column(primary_key=True, default=uuid4)
    institution_id: Mapped[UUID]
    configuration_id: Mapped[UUID] = mapped_column(index=True)
    relation_type: Mapped[str]
    from_provision: Mapped[UUID]
    to_provision: Mapped[UUID | None]
    external_instrument: Mapped[str | None]
    stated_in: Mapped[UUID | None]
    prevails: Mapped[UUID | None]
    effective_from: Mapped[date | None]
    status: Mapped[str]


class ServiceCatalog(Base):
    """Uma linha por competência e prova na versão publicada."""

    __tablename__ = "service_catalogs"
    __table_args__ = (
        _reference("configuration_id", "evidence_configurations"),
        _reference("source_provision"),
        CheckConstraint("valid_until >= valid_from"),
        CheckConstraint(
            "status = 'unverified' OR (status = 'documented' AND source_provision IS NOT NULL)"
        ),
    )

    id: Mapped[UUID] = mapped_column(primary_key=True, default=uuid4)
    institution_id: Mapped[UUID]
    configuration_id: Mapped[UUID] = mapped_column(index=True)
    service_id: Mapped[str]
    name: Mapped[str]
    email: Mapped[str | None]
    url: Mapped[str | None]
    intervention_kind: Mapped[str]
    matter: Mapped[str]
    scope: Mapped[dict[str, str]] = mapped_column(JSONB)
    source_provision: Mapped[UUID | None]
    valid_from: Mapped[date | None]
    valid_until: Mapped[date | None]
    status: Mapped[str]
    routing_limits: Mapped[str | None]
