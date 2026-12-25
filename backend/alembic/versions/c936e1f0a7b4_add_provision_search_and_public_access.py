"""add provision fragments, public access and institution timezone

Revision ID: c936e1f0a7b4
Revises: b712ad507ed3
Create Date: 2026-12-24 20:05:00

"""

from typing import Sequence, Union

import sqlalchemy as sa
from alembic import op
from sqlalchemy.dialects import postgresql

revision: str = "c936e1f0a7b4"
down_revision: Union[str, Sequence[str], None] = "b712ad507ed3"
branch_labels: Union[str, Sequence[str], None] = None
depends_on: Union[str, Sequence[str], None] = None

_SEARCH_VECTOR = (
    "CASE "
    "WHEN lower(split_part(language, '-', 1)) = 'pt' "
    "THEN to_tsvector('portuguese'::regconfig, normalized_content) "
    "WHEN lower(split_part(language, '-', 1)) = 'en' "
    "THEN to_tsvector('english'::regconfig, normalized_content) "
    "ELSE to_tsvector('simple'::regconfig, normalized_content) "
    "END"
)


def upgrade() -> None:
    """Nenhum documento passa a público e nenhuma configuração anterior é indexada."""

    op.add_column(
        "documents",
        sa.Column("is_public", sa.Boolean(), server_default=sa.text("false"), nullable=False),
    )
    op.create_check_constraint(
        "ck_documents_public_without_roles",
        "documents",
        "NOT is_public OR cardinality(access_roles) = 0",
    )
    op.add_column(
        "institutions",
        sa.Column("timezone", sa.String(64), server_default="UTC", nullable=False),
    )
    op.create_table(
        "public_sessions",
        sa.Column("id", sa.Uuid(), nullable=False),
        sa.Column("institution_id", sa.Uuid(), nullable=False),
        sa.Column("token_hash", sa.String(), nullable=False),
        sa.Column("created_at", sa.DateTime(timezone=True), nullable=False),
        sa.Column("expires_at", sa.DateTime(timezone=True), nullable=False),
        sa.CheckConstraint("expires_at > created_at"),
        sa.ForeignKeyConstraint(["institution_id"], ["institutions.id"]),
        sa.PrimaryKeyConstraint("id"),
        sa.UniqueConstraint("token_hash"),
    )
    op.create_index("ix_public_sessions_institution_id", "public_sessions", ["institution_id"])
    op.create_table(
        "access_refusals",
        sa.Column("id", sa.Uuid(), nullable=False),
        sa.Column("institution_id", sa.Uuid(), nullable=False),
        sa.Column("user_id", sa.Uuid(), nullable=False),
        sa.Column("role", sa.String(), nullable=False),
        sa.Column("operation", sa.String(), nullable=False),
        sa.Column("ground", sa.String(), nullable=False),
        sa.Column(
            "created_at",
            sa.DateTime(timezone=True),
            server_default=sa.text("now()"),
            nullable=False,
        ),
        sa.ForeignKeyConstraint(["institution_id"], ["institutions.id"]),
        sa.ForeignKeyConstraint(
            ["user_id", "institution_id"], ["users.id", "users.institution_id"]
        ),
        sa.PrimaryKeyConstraint("id"),
    )
    op.create_index("ix_access_refusals_institution_id", "access_refusals", ["institution_id"])
    op.create_table(
        "provision_fragments",
        sa.Column("id", sa.Uuid(), nullable=False),
        sa.Column("institution_id", sa.Uuid(), nullable=False),
        sa.Column("configuration_id", sa.Uuid(), nullable=False),
        sa.Column("provision_id", sa.Uuid(), nullable=False),
        sa.Column("position", sa.Integer(), nullable=False),
        sa.Column("title", sa.String(), nullable=False),
        sa.Column("locator", sa.String(), nullable=False),
        sa.Column("language", sa.String(), nullable=False),
        sa.Column("content", sa.String(), nullable=False),
        sa.Column("normalized_content", sa.String(), nullable=False),
        sa.Column(
            "search_vector",
            postgresql.TSVECTOR(),
            sa.Computed(_SEARCH_VECTOR, persisted=True),
            nullable=True,
        ),
        sa.ForeignKeyConstraint(
            ["configuration_id", "institution_id"],
            ["evidence_configurations.id", "evidence_configurations.institution_id"],
        ),
        sa.ForeignKeyConstraint(
            ["provision_id", "institution_id"], ["provisions.id", "provisions.institution_id"]
        ),
        sa.PrimaryKeyConstraint("id"),
        sa.UniqueConstraint("configuration_id", "position"),
    )
    op.create_index(
        "ix_provision_fragments_search_vector",
        "provision_fragments",
        ["search_vector"],
        postgresql_using="gin",
    )
    # A mesma proteção das relações: só a transação que publica pode inserir.
    op.execute("""
        CREATE TRIGGER immutable_evidence BEFORE UPDATE OR DELETE OR INSERT
        ON provision_fragments FOR EACH ROW EXECUTE FUNCTION reject_evidence_change()
    """)


def downgrade() -> None:
    """Remover o acesso público e os fragmentos. As configurações mantêm-se legíveis."""

    op.drop_table("provision_fragments")
    op.drop_table("access_refusals")
    op.drop_table("public_sessions")
    op.drop_column("institutions", "timezone")
    op.drop_constraint("ck_documents_public_without_roles", "documents", type_="check")
    op.drop_column("documents", "is_public")
    # O contrato anterior recusa campos desconhecidos na cópia das disposições.
    # Retira-se apenas a chave acrescentada por esta fase.
    op.execute("ALTER TABLE evidence_configurations DISABLE TRIGGER immutable_evidence")
    op.execute("""
        UPDATE evidence_configurations SET provisions = (
            SELECT coalesce(jsonb_agg(item - 'is_public' ORDER BY place), '[]'::jsonb)
            FROM jsonb_array_elements(provisions) WITH ORDINALITY AS entry(item, place)
        )
    """)
    op.execute("ALTER TABLE evidence_configurations ENABLE TRIGGER immutable_evidence")
