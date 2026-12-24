"""Verificação da migração de disposições sobre um documento anterior."""

from uuid import uuid4

import pytest
from alembic import command
from alembic.config import Config
from sqlalchemy import create_engine, inspect, text
from sqlalchemy.exc import DBAPIError

from app.core.config import settings
from tests.test_migrations import BACKEND_DIR, _insert_institution_and_user
from tests.test_migrations import migrations_database_url as migrations_database_url


def test_registry_round_trip(migrations_database_url: str, monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.setattr(settings, "database_url", migrations_database_url)
    cfg = Config(str(BACKEND_DIR / "alembic.ini"))
    command.upgrade(cfg, "a8c4e2f6b1d9")
    engine = create_engine(migrations_database_url)
    try:
        tenant, actor = _insert_institution_and_user(engine, role="knowledge_manager")
        args = dict(doc=uuid4(), tenant=tenant, actor=actor, config=uuid4())
        with engine.begin() as conn:
            conn.execute(
                text("""
                INSERT INTO documents (id, institution_id, created_by_user_id, title, language,
                    official_source, is_active, valid_from, access_roles)
                VALUES (:doc, :tenant, :actor, 'Anterior', 'pt', true, true,
                    '2020-01-01', ARRAY['staff'])
            """),
                args,
            )
        command.upgrade(cfg, "head")
        with engine.begin() as conn:
            assert conn.execute(text("SELECT instrument_type FROM documents")).scalar_one() is None
            conn.execute(
                text("""
                INSERT INTO evidence_configurations (id, institution_id, published_by,
                    version, material_facts, max_alternatives, provisions)
                VALUES (:config, :tenant, :actor, 1, '[]', 3, '[]')
            """),
                args,
            )
            entry = text("""
                INSERT INTO service_catalogs (id, configuration_id, institution_id,
                    service_id, name, intervention_kind, matter, scope, status)
                VALUES (:id, :config, :tenant, 'desk', 'Balcão', 'act', 'test', '{}', 'unverified')
            """)
            conn.execute(entry, args | {"id": uuid4()})
        with pytest.raises(DBAPIError, match="immutable"), engine.begin() as conn:
            conn.execute(entry, args | {"id": uuid4()})
        for statement in (
            "UPDATE evidence_configurations SET version=2",
            "DELETE FROM evidence_configurations",
            "DELETE FROM service_catalogs",
        ):
            with pytest.raises(DBAPIError, match="immutable"), engine.begin() as conn:
                conn.execute(text(statement))
        tables = {
            "provisions",
            "provision_relations",
            "service_catalogs",
            "evidence_configurations",
        }
        assert tables <= set(inspect(engine).get_table_names())
        command.downgrade(cfg, "a8c4e2f6b1d9")
        assert tables.isdisjoint(inspect(engine).get_table_names())
        assert "instrument_type" not in {
            c["name"] for c in inspect(engine).get_columns("documents")
        }
        command.upgrade(cfg, "head")
        with engine.connect() as conn:
            row = conn.execute(text("SELECT title, access_roles, valid_from FROM documents")).one()
            assert (row.title, row.access_roles, str(row.valid_from)) == (
                "Anterior",
                ["staff"],
                "2020-01-01",
            )
    finally:
        engine.dispose()
