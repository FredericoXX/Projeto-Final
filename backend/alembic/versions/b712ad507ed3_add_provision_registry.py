"""add provision registry and evidence configurations

Revision ID: b712ad507ed3
Revises: a8c4e2f6b1d9
Create Date: 2026-12-24 16:15:11.654908

"""

from typing import Sequence, Union

import sqlalchemy as sa
from alembic import op
from sqlalchemy.dialects import postgresql

# Identificadores da revisão, usados pelo Alembic.
revision: str = "b712ad507ed3"
down_revision: Union[str, Sequence[str], None] = "a8c4e2f6b1d9"
branch_labels: Union[str, Sequence[str], None] = None
depends_on: Union[str, Sequence[str], None] = None


def upgrade() -> None:
    """Acrescentar os registos e preservar todos os valores anteriores."""

    op.create_table(
        "evidence_configurations",
        sa.Column("id", sa.Uuid(), nullable=False),
        sa.Column("institution_id", sa.Uuid(), nullable=False),
        sa.Column("version", sa.Integer(), nullable=False),
        sa.Column("published_by", sa.Uuid(), nullable=False),
        sa.Column(
            "published_at",
            sa.DateTime(timezone=True),
            server_default=sa.text("now()"),
            nullable=False,
        ),
        sa.Column("material_facts", postgresql.JSONB(astext_type=sa.Text()), nullable=False),
        sa.Column("max_alternatives", sa.Integer(), nullable=False),
        sa.Column("provisions", postgresql.JSONB(astext_type=sa.Text()), nullable=False),
        sa.CheckConstraint("version > 0 AND max_alternatives > 0"),
        sa.ForeignKeyConstraint(
            ["institution_id"],
            ["institutions.id"],
        ),
        sa.ForeignKeyConstraint(
            ["published_by", "institution_id"],
            ["users.id", "users.institution_id"],
        ),
        sa.PrimaryKeyConstraint("id"),
        sa.UniqueConstraint("id", "institution_id"),
        sa.UniqueConstraint("institution_id", "version"),
    )
    op.create_table(
        "provisions",
        sa.Column("id", sa.Uuid(), nullable=False),
        sa.Column("institution_id", sa.Uuid(), nullable=False),
        sa.Column("document_id", sa.Uuid(), nullable=False),
        sa.Column("version_id", sa.Uuid(), nullable=False),
        sa.Column("locator", sa.String(), nullable=False),
        sa.Column("kind", sa.String(), nullable=False),
        sa.Column("text", sa.String(), nullable=False),
        sa.Column("source_span", postgresql.JSONB(astext_type=sa.Text()), nullable=False),
        sa.Column("file_pages", postgresql.JSONB(astext_type=sa.Text()), nullable=False),
        sa.Column("printed_pages", postgresql.JSONB(astext_type=sa.Text()), nullable=False),
        sa.Column("target_instrument", sa.String(), nullable=True),
        sa.Column("introduced_by", sa.Uuid(), nullable=True),
        sa.Column("scope", postgresql.JSONB(astext_type=sa.Text()), nullable=False),
        sa.Column("published_on", sa.Date(), nullable=True),
        sa.Column("signed_on", sa.Date(), nullable=True),
        sa.Column("observed_on", sa.Date(), nullable=True),
        sa.Column("effective_from", sa.Date(), nullable=True),
        sa.Column("effective_until", sa.Date(), nullable=True),
        sa.Column("evidence_status", sa.String(), nullable=False),
        sa.Column("confirmed_by", sa.Uuid(), nullable=True),
        sa.Column("confirmed_at", sa.DateTime(timezone=True), nullable=True),
        sa.CheckConstraint(
            "(evidence_status = 'draft' AND confirmed_by IS NULL AND confirmed_at IS NULL) OR (evidence_status IN ('verified','unverified') AND confirmed_by IS NOT NULL AND confirmed_at IS NOT NULL)"
        ),
        sa.CheckConstraint("effective_until >= effective_from"),
        sa.CheckConstraint("introduced_by IS NULL OR introduced_by <> id"),
        sa.ForeignKeyConstraint(
            ["confirmed_by", "institution_id"],
            ["users.id", "users.institution_id"],
        ),
        sa.ForeignKeyConstraint(
            ["introduced_by", "institution_id"],
            ["provisions.id", "provisions.institution_id"],
        ),
        sa.ForeignKeyConstraint(
            ["version_id", "document_id", "institution_id"],
            [
                "document_versions.id",
                "document_versions.document_id",
                "document_versions.institution_id",
            ],
        ),
        sa.PrimaryKeyConstraint("id"),
        sa.UniqueConstraint("id", "institution_id"),
    )
    op.create_index(op.f("ix_provisions_document_id"), "provisions", ["document_id"], unique=False)
    op.create_index(
        op.f("ix_provisions_institution_id"), "provisions", ["institution_id"], unique=False
    )
    op.create_index(op.f("ix_provisions_version_id"), "provisions", ["version_id"], unique=False)
    op.create_table(
        "provision_relations",
        sa.Column("id", sa.Uuid(), nullable=False),
        sa.Column("institution_id", sa.Uuid(), nullable=False),
        sa.Column("configuration_id", sa.Uuid(), nullable=False),
        sa.Column("relation_type", sa.String(), nullable=False),
        sa.Column("from_provision", sa.Uuid(), nullable=False),
        sa.Column("to_provision", sa.Uuid(), nullable=True),
        sa.Column("external_instrument", sa.String(), nullable=True),
        sa.Column("stated_in", sa.Uuid(), nullable=True),
        sa.Column("prevails", sa.Uuid(), nullable=True),
        sa.Column("effective_from", sa.Date(), nullable=True),
        sa.Column("status", sa.String(), nullable=False),
        sa.CheckConstraint("relation_type IN ('amends','replaces','refers_to')"),
        sa.CheckConstraint(
            "status = 'unverified' OR (status = 'documented' AND stated_in IS NOT NULL)"
        ),
        sa.CheckConstraint("(to_provision IS NULL) <> (external_instrument IS NULL)"),
        sa.CheckConstraint("from_provision <> to_provision"),
        sa.ForeignKeyConstraint(
            ["configuration_id", "institution_id"],
            ["evidence_configurations.id", "evidence_configurations.institution_id"],
        ),
        sa.ForeignKeyConstraint(
            ["from_provision", "institution_id"],
            ["provisions.id", "provisions.institution_id"],
        ),
        sa.ForeignKeyConstraint(
            ["prevails", "institution_id"],
            ["provisions.id", "provisions.institution_id"],
        ),
        sa.ForeignKeyConstraint(
            ["stated_in", "institution_id"],
            ["provisions.id", "provisions.institution_id"],
        ),
        sa.ForeignKeyConstraint(
            ["to_provision", "institution_id"],
            ["provisions.id", "provisions.institution_id"],
        ),
        sa.PrimaryKeyConstraint("id"),
    )
    op.create_index(
        op.f("ix_provision_relations_configuration_id"),
        "provision_relations",
        ["configuration_id"],
        unique=False,
    )
    op.create_table(
        "service_catalogs",
        sa.Column("id", sa.Uuid(), nullable=False),
        sa.Column("institution_id", sa.Uuid(), nullable=False),
        sa.Column("configuration_id", sa.Uuid(), nullable=False),
        sa.Column("service_id", sa.String(), nullable=False),
        sa.Column("name", sa.String(), nullable=False),
        sa.Column("email", sa.String(), nullable=True),
        sa.Column("url", sa.String(), nullable=True),
        sa.Column("intervention_kind", sa.String(), nullable=False),
        sa.Column("matter", sa.String(), nullable=False),
        sa.Column("scope", postgresql.JSONB(astext_type=sa.Text()), nullable=False),
        sa.Column("source_provision", sa.Uuid(), nullable=True),
        sa.Column("valid_from", sa.Date(), nullable=True),
        sa.Column("valid_until", sa.Date(), nullable=True),
        sa.Column("status", sa.String(), nullable=False),
        sa.Column("routing_limits", sa.String(), nullable=True),
        sa.CheckConstraint(
            "status = 'unverified' OR (status = 'documented' AND source_provision IS NOT NULL)"
        ),
        sa.CheckConstraint("valid_until >= valid_from"),
        sa.ForeignKeyConstraint(
            ["configuration_id", "institution_id"],
            ["evidence_configurations.id", "evidence_configurations.institution_id"],
        ),
        sa.ForeignKeyConstraint(
            ["source_provision", "institution_id"],
            ["provisions.id", "provisions.institution_id"],
        ),
        sa.PrimaryKeyConstraint("id"),
    )
    op.create_index(
        op.f("ix_service_catalogs_configuration_id"),
        "service_catalogs",
        ["configuration_id"],
        unique=False,
    )
    op.add_column("documents", sa.Column("instrument_type", sa.String(), nullable=True))
    op.add_column("documents", sa.Column("instrument_number", sa.String(), nullable=True))
    op.add_column("documents", sa.Column("issuing_body", sa.String(), nullable=True))
    op.add_column("documents", sa.Column("authority_status", sa.String(), nullable=True))
    op.add_column("documents", sa.Column("authority_source", sa.String(), nullable=True))

    # As versões publicadas e as provas de cada versão são apenas de leitura.
    op.execute("""
        CREATE FUNCTION reject_evidence_change() RETURNS trigger LANGUAGE plpgsql AS $$
        BEGIN
            IF TG_OP = 'INSERT' THEN
                -- As linhas filhas só podem entrar na transação que publica a versão.
                IF EXISTS (
                    SELECT 1 FROM evidence_configurations
                     WHERE id = NEW.configuration_id
                       AND institution_id = NEW.institution_id
                       AND xmin = pg_current_xact_id()::xid
                ) THEN
                    RETURN NEW;
                END IF;
            END IF;
            RAISE EXCEPTION 'Published evidence is immutable';
        END;
        $$
    """)
    for table in ("evidence_configurations", "provision_relations", "service_catalogs"):
        events = "UPDATE OR DELETE"
        if table != "evidence_configurations":
            events += " OR INSERT"
        op.execute(f"""
            CREATE TRIGGER immutable_evidence BEFORE {events} ON {table}
            FOR EACH ROW EXECUTE FUNCTION reject_evidence_change()
        """)


def downgrade() -> None:
    """Remover apenas o registo novo, incluindo as suas versões publicadas."""

    op.drop_column("documents", "authority_source")
    op.drop_column("documents", "authority_status")
    op.drop_column("documents", "issuing_body")
    op.drop_column("documents", "instrument_number")
    op.drop_column("documents", "instrument_type")
    op.drop_index(op.f("ix_service_catalogs_configuration_id"), table_name="service_catalogs")
    op.drop_table("service_catalogs")
    op.drop_index(op.f("ix_provision_relations_configuration_id"), table_name="provision_relations")
    op.drop_table("provision_relations")
    op.drop_index(op.f("ix_provisions_version_id"), table_name="provisions")
    op.drop_index(op.f("ix_provisions_institution_id"), table_name="provisions")
    op.drop_index(op.f("ix_provisions_document_id"), table_name="provisions")
    op.drop_table("provisions")
    op.drop_table("evidence_configurations")
    op.execute("DROP FUNCTION reject_evidence_change()")
