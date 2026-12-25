"""add diagnosis procedures and restricted subjects

Revision ID: d1a9e4c7b052
Revises: c936e1f0a7b4
Create Date: 2026-12-25 02:05:00

"""

from typing import Sequence, Union

import sqlalchemy as sa
from alembic import op
from sqlalchemy.dialects import postgresql

revision: str = "d1a9e4c7b052"
down_revision: Union[str, Sequence[str], None] = "c936e1f0a7b4"
branch_labels: Union[str, Sequence[str], None] = None
depends_on: Union[str, Sequence[str], None] = None


def upgrade() -> None:
    """As versões anteriores ficam sem procedimentos: continuam pesquisáveis."""

    for name in ("procedures", "restricted_subjects"):
        op.add_column(
            "evidence_configurations",
            sa.Column(
                name,
                postgresql.JSONB(astext_type=sa.Text()),
                server_default=sa.text("'[]'::jsonb"),
                nullable=False,
            ),
        )


def downgrade() -> None:
    """Elimina procedimentos e assuntos reservados. O resto da versão mantém-se."""

    op.drop_column("evidence_configurations", "restricted_subjects")
    op.drop_column("evidence_configurations", "procedures")
