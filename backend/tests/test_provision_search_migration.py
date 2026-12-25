"""Ida e volta da migração da pesquisa e do acesso público, com dados anteriores."""

import logging
from uuid import uuid4

import pytest
from alembic import command
from alembic.config import Config
from sqlalchemy import create_engine, inspect, text
from sqlalchemy.exc import DBAPIError

from app.core.config import settings
from tests.test_migrations import BACKEND_DIR, _insert_institution_and_user
from tests.test_migrations import migrations_database_url as migrations_database_url

BEFORE = "b712ad507ed3"


def test_migrations_keep_application_loggers_enabled(
    migrations_database_url: str, monkeypatch: pytest.MonkeyPatch
) -> None:
    monkeypatch.setattr(settings, "database_url", migrations_database_url)
    logger = logging.getLogger("app.migration_probe")
    command.upgrade(Config(str(BACKEND_DIR / "alembic.ini")), "head")
    assert logger.disabled is False


def test_search_round_trip(migrations_database_url: str, monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.setattr(settings, "database_url", migrations_database_url)
    cfg = Config(str(BACKEND_DIR / "alembic.ini"))
    command.upgrade(cfg, BEFORE)
    engine = create_engine(migrations_database_url)
    publish = text("""
        INSERT INTO evidence_configurations (id, institution_id, published_by, version,
            material_facts, max_alternatives, provisions)
        VALUES (:config, :tenant, :actor, :version, '[]', 3, CAST(:items AS jsonb))
    """)
    try:
        tenant, actor = _insert_institution_and_user(engine, role="knowledge_manager")
        args = dict(doc=uuid4(), version_id=uuid4(), item=uuid4(), tenant=tenant, actor=actor)
        with engine.begin() as conn:
            conn.execute(
                text("""
                INSERT INTO documents (id, institution_id, created_by_user_id, title, language,
                    official_source, is_active)
                VALUES (:doc, :tenant, :actor, 'Anterior', 'pt', true, true)
            """),
                args,
            )
            conn.execute(
                text("""
                INSERT INTO document_versions (id, document_id, institution_id,
                    uploaded_by_user_id, version_number, original_filename, storage_path,
                    mime_type, size_bytes, checksum_sha256, processing_status)
                VALUES (:version_id, :doc, :tenant, :actor, 1, 'a.txt', 'a', 'text/plain', 1,
                    repeat('a', 64), 'processed')
            """),
                args,
            )
            conn.execute(
                text("""
                INSERT INTO provisions (id, institution_id, document_id, version_id, locator,
                    kind, text, source_span, file_pages, printed_pages, scope, evidence_status)
                VALUES (:item, :tenant, :doc, :version_id, '1', 'article', 'x', '[]', '[]', '[]',
                    '{}', 'draft')
            """),
                args,
            )
            old = dict(config=uuid4(), version=1, items='[{"title": "b"}, {"title": "a"}]')
            conn.execute(publish, args | old)
        command.upgrade(cfg, "head")
        fragment = text("""
            INSERT INTO provision_fragments (id, institution_id, configuration_id, provision_id,
                position, title, locator, language, content, normalized_content)
            VALUES (:id, :tenant, :config, :item, 0, 't', 'l', 'pt', 'Matrículas', 'matriculas')
        """)
        with engine.begin() as conn:
            assert conn.execute(text("SELECT is_public FROM documents")).scalar_one() is False
            assert conn.execute(text("SELECT timezone FROM institutions")).scalar_one() == "UTC"
            assert not conn.execute(text("SELECT 1 FROM provision_fragments")).all()
            new = dict(config=uuid4(), version=2, items='[{"title": "c", "is_public": true}]')
            conn.execute(publish, args | new)
            conn.execute(fragment, args | new | {"id": uuid4()})
            assert conn.execute(
                text("SELECT search_vector @@ to_tsquery('portuguese', 'matricula') "
                     "FROM provision_fragments")
            ).scalar_one()
        for statement in (
            "UPDATE provision_fragments SET content = 'y'",
            "DELETE FROM provision_fragments",
        ):
            with pytest.raises(DBAPIError, match="immutable"), engine.begin() as conn:
                conn.execute(text(statement))
        # Uma versão anterior só ganha fragmentos com uma nova publicação.
        with pytest.raises(DBAPIError, match="immutable"), engine.begin() as conn:
            conn.execute(fragment, args | old | {"id": uuid4()})

        command.downgrade(cfg, BEFORE)
        inspector = inspect(engine)
        assert {"provision_fragments", "public_sessions", "access_refusals"}.isdisjoint(
            inspector.get_table_names()
        )
        assert "is_public" not in {c["name"] for c in inspector.get_columns("documents")}
        assert "timezone" not in {c["name"] for c in inspector.get_columns("institutions")}
        with engine.connect() as conn:
            snapshots = conn.execute(
                text("SELECT provisions FROM evidence_configurations ORDER BY version")
            ).scalars()
            assert list(snapshots) == [[{"title": "b"}, {"title": "a"}], [{"title": "c"}]]
        with pytest.raises(DBAPIError, match="immutable"), engine.begin() as conn:
            conn.execute(text("UPDATE evidence_configurations SET version = 9"))
        command.upgrade(cfg, "head")
        with engine.connect() as conn:
            row = conn.execute(text("SELECT title, is_public FROM documents")).one()
            assert tuple(row) == ("Anterior", False)
    finally:
        engine.dispose()
