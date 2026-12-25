"""Publicação dos procedimentos e ida e volta da migração, com versões anteriores."""

from uuid import uuid4

import pytest
from alembic import command
from alembic.config import Config
from fastapi.testclient import TestClient
from pydantic import ValidationError
from sqlalchemy import create_engine, inspect, text

from app.core.config import settings
from app.schemas.evidence import Publication
from tests.diagnosis_support import fact, procedure, publish
from tests.evidence_support import source
from tests.test_document_role_authorization import _world
from tests.test_evidence_api import CONFIG
from tests.test_migrations import BACKEND_DIR, _insert_institution_and_user
from tests.test_migrations import migrations_database_url as migrations_database_url

BEFORE = "c936e1f0a7b4"
ADDED = {"procedures", "restricted_subjects"}


def test_diagnosis_configuration_round_trip(
    migrations_database_url: str, monkeypatch: pytest.MonkeyPatch
) -> None:
    monkeypatch.setattr(settings, "database_url", migrations_database_url)
    cfg = Config(str(BACKEND_DIR / "alembic.ini"))
    command.upgrade(cfg, BEFORE)
    engine = create_engine(migrations_database_url)

    def columns() -> set[str]:
        return {c["name"] for c in inspect(engine).get_columns("evidence_configurations")}

    kept = text("SELECT version, provisions, material_facts FROM evidence_configurations")
    try:
        tenant, actor = _insert_institution_and_user(engine, role="knowledge_manager")
        with engine.begin() as conn:
            conn.execute(
                text("""
                INSERT INTO evidence_configurations (id, institution_id, published_by, version,
                    material_facts, max_alternatives, provisions)
                VALUES (:id, :tenant, :actor, 1, '["phase"]', 3, '[{"title": "a"}]')
            """),
                {"id": uuid4(), "tenant": tenant, "actor": actor},
            )
            before = conn.execute(kept).all()
        for _ in range(2):
            command.upgrade(cfg, "head")
            assert columns() >= ADDED
            with engine.begin() as conn:
                row = conn.execute(
                    text("SELECT procedures, restricted_subjects FROM evidence_configurations")
                ).one()
                assert tuple(row) == ([], []) and conn.execute(kept).all() == before
            command.downgrade(cfg, BEFORE)
            assert not columns() & ADDED
            with engine.begin() as conn:
                assert conn.execute(kept).all() == before
    finally:
        engine.dispose()


def test_published_procedures_are_returned_to_the_manager(client: TestClient) -> None:
    _, manager = _world(client)
    _, rule = source(client, manager, "Regra fictícia de matrícula.")
    chosen = [procedure(fact("phase", ["2", "1"]))]
    subjects = [{"code": "outra_conta", "label": "Outra conta", "roles": ["staff"]}]
    created = publish(client, manager, [rule], procedures=chosen, subjects=subjects)
    read = client.get(f"{CONFIG}/{created['version']}", headers=manager)
    assert read.status_code == 200, read.text
    assert read.json()["procedures"] == chosen
    assert read.json()["restricted_subjects"] == subjects
    # Uma publicação como as anteriores continua válida.
    old = {"provision_ids": [rule], "relations": [], "services": [], "material_facts": []}
    plain = client.post(CONFIG, headers=manager, json=old)
    assert plain.status_code == 201
    read = client.get(f"{CONFIG}/{plain.json()['version']}", headers=manager).json()
    assert read["procedures"] == read["restricted_subjects"] == []


@pytest.mark.parametrize(
    "fields",
    [
        {"procedures": [procedure(), procedure()]},
        {"procedures": [procedure(fact("phase"), fact("phase"))]},
        {"procedures": [procedure(fact("outro"))]},
        {"procedures": [procedure(fact("phase", ["1", "1"]))]},
        {"procedures": [procedure(fact("phase", supply="talvez"))]},
        {"procedures": [procedure() | {"matters": []}]},
        {
            "procedures": [procedure(fact("request_meaning"))],
            "material_facts": ["request_meaning"],
        },
        {"restricted_subjects": [{"code": "a", "label": "A", "roles": ["reitor"]}]},
        {"restricted_subjects": [{"code": "a", "label": "A"}] * 2},
    ],
)
def test_incoherent_procedures_are_not_published(fields: dict) -> None:
    valid = {"provision_ids": [uuid4()], "material_facts": ["phase"]}
    Publication.model_validate(valid | {"procedures": [procedure(fact("phase"))]})
    with pytest.raises(ValidationError):
        Publication.model_validate(valid | fields)
