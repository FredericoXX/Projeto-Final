"""Exportação do corpus admissível para a anotação humana (P2).

Documentos, casos e instituições sintéticos, só para fixar o comportamento do
código: nada aqui é material institucional real, anotação ou resultado.
"""

import hashlib
import io
import json
import uuid
from datetime import date
from pathlib import Path
from typing import Any
from uuid import UUID

import pytest
from fastapi.testclient import TestClient
from sqlalchemy.orm import Session, sessionmaker

from app.evaluation.policy_v1.corpus_inventory import (
    collect_corpus_inventory,
    corpus_inventory_bytes,
)
from app.models.institution import Institution
from tests.decision_support import World, make_world

REFERENCE = "2026-10-01"
STUDENT_PT = {
    "Regulamento vigente (sintético)",
    "Calendário até à data (sintético)",
    "Calendário desde a data (sintético)",
    "Regulamento versionado (sintético)",
}
#: Chaves que denunciariam saídas dos sistemas ou juízos no material.
FORBIDDEN_KEYS = {
    "message",
    "action",
    "rule",
    "estimates",
    "acceptable",
    "acceptable_actions",
    "preferred_action",
    "criteria",
    "rating",
    "ratings",
    "labels",
    "trace",
    "answer",
    "cited_evidence_ids",
    "outcomes",
    "packets",
    "d1",
    "d2",
    "d3",
    "d4",
    "d5",
    "d6",
}


def _upload(client: TestClient, world: World, document_id: str, content: str) -> None:
    version = client.post(
        f"/api/v1/documents/{document_id}/versions",
        files={"file": (f"{uuid.uuid4().hex}.txt", io.BytesIO(content.encode()), "text/plain")},
        headers=world.manager,
    )
    assert version.status_code == 201, version.text
    assert version.json()["processing_status"] == "processed"


def _document(
    client: TestClient, world: World, title: str, content: str, **fields: Any
) -> str:
    payload = {"title": title, "language": "pt", "official_source": True, "access_roles": []}
    payload.update(fields)
    response = client.post("/api/v1/documents", json=payload, headers=world.manager)
    assert response.status_code == 201, response.text
    document_id: str = response.json()["id"]
    _upload(client, world, document_id, content)
    return document_id


def _case(case_id: str, role: str, *, language: str = "pt", official_only: bool = True) -> dict:
    return {
        "case_id": case_id,
        "query": "Qual é o prazo de matrícula?",
        "language": language,
        "reference_date": REFERENCE,
        "requester_role": role,
        "official_only": official_only,
        "family": "F01",
        "source_kind": "synthetic",
    }


@pytest.fixture
def pilot(
    client: TestClient,
    test_session_factory: sessionmaker[Session],
    tmp_path: Path,
    monkeypatch: pytest.MonkeyPatch,
) -> dict[str, Any]:
    """Uma instituição de piloto sintética, outra instituição e casos já fixados."""
    world = make_world(client)
    _document(client, world, "Regulamento vigente (sintético)", "O prazo termina a 30 de setembro.")
    _document(
        client,
        world,
        "Calendário caducado (sintético)",
        "Prazo caducado.",
        valid_until="2026-09-30",
    )
    _document(
        client, world, "Calendário até à data (sintético)", "Prazo até hoje.", valid_until=REFERENCE
    )
    _document(
        client,
        world,
        "Calendário desde a data (sintético)",
        "Prazo desde hoje.",
        valid_from=REFERENCE,
    )
    _document(
        client, world, "Calendário futuro (sintético)", "Prazo futuro.", valid_from="2026-10-02"
    )
    _document(
        client, world, "Normas internas (sintético)", "Só para serviços.", access_roles=["staff"]
    )
    _document(
        client, world, "Nota não oficial (sintético)", "Nota informal.", official_source=False
    )
    _document(
        client, world, "Regulation (synthetic)", "The deadline is 30 September.", language="en"
    )
    inactive = _document(client, world, "Documento inativo (sintético)", "Texto inativo.")
    assert client.patch(
        f"/api/v1/documents/{inactive}", json={"is_active": False}, headers=world.manager
    ).status_code == 200
    versioned = _document(
        client, world, "Regulamento versionado (sintético)", "Versão antiga do regulamento."
    )
    _upload(client, world, versioned, "Versão nova do regulamento.")

    other = make_world(client)
    _document(client, other, "Documento de outra instituição", "Conteúdo alheio ao piloto.")

    with test_session_factory() as db:
        code = db.get_one(Institution, UUID(world.institution_id)).code
    cases = {
        "schema_version": "policy_v1_cases_1",
        "set_id": "policy-v1-dev-annotation",
        "corpus": "P2",
        "institution_code": code,
        "cases": [
            _case("C-STUDENT", "student"),
            _case("C-STAFF", "staff"),
            _case("C-UNOFFICIAL", "student", official_only=False),
            _case("C-EN", "student", language="en"),
        ],
    }
    raw = tmp_path / "cases.json"
    raw.write_text(json.dumps(cases, ensure_ascii=False), encoding="utf-8")

    from scripts import export_policy_v1_annotation_material as exporter
    from scripts import export_policy_v1_case_snapshots as binder

    monkeypatch.setattr(binder, "SessionLocal", test_session_factory)
    monkeypatch.setattr(exporter, "SessionLocal", test_session_factory)
    monkeypatch.setattr(exporter, "git_state", lambda repository: ("c" * 40, True))
    bound = tmp_path / "cases-bound.json"
    assert binder.main(["--cases", str(raw), "--output", str(bound)]) == 0
    return {
        "world": world,
        "code": code,
        "bound": bound,
        "institutions": (UUID(world.institution_id), UUID(other.institution_id)),
        "main": exporter.main,
    }


def _inventories(factory: sessionmaker[Session], ids: tuple[UUID, ...]) -> list[bytes]:
    with factory() as db:
        return [corpus_inventory_bytes(collect_corpus_inventory(db, i)) for i in ids]


def _export(pilot: dict[str, Any], out: Path, *extra: str) -> int:
    argv = ["--cases", str(pilot["bound"]), "--institution-code", pilot["code"]]
    return int(pilot["main"]([*argv, "--output-dir", str(out), *extra]))


def _materials(out: Path) -> dict[str, dict[str, Any]]:
    manifest = json.loads((out / "annotation-manifest.json").read_text(encoding="utf-8"))
    return {
        entry["case_id"]: json.loads((out / entry["files"]["json"]).read_text(encoding="utf-8"))
        for entry in manifest["cases"]
    }


def _titles(material: dict[str, Any]) -> set[str]:
    return {document["title"] for document in material["admissible_corpus"]["documents"]}


def _keys(value: Any) -> set[str]:
    if isinstance(value, dict):
        return set(value) | {k for item in value.values() for k in _keys(item)}
    if isinstance(value, list):
        return {k for item in value for k in _keys(item)}
    return set()


def test_each_case_receives_its_full_admissible_corpus(
    pilot: dict[str, Any],
    tmp_path: Path,
    test_session_factory: sessionmaker[Session],
    capsys: pytest.CaptureFixture[str],
) -> None:
    before = _inventories(test_session_factory, pilot["institutions"])
    out = tmp_path / "material"

    assert _export(pilot, out) == 0

    materials = _materials(out)
    # Papel, oficialidade, idioma, vigência (limites inclusivos), atividade e isolamento.
    assert _titles(materials["C-STUDENT"]) == STUDENT_PT
    assert _titles(materials["C-STAFF"]) == STUDENT_PT | {"Normas internas (sintético)"}
    assert _titles(materials["C-UNOFFICIAL"]) == STUDENT_PT | {"Nota não oficial (sintético)"}
    assert _titles(materials["C-EN"]) == {"Regulation (synthetic)"}
    # Só a versão efetiva (a última processada).
    versioned = next(
        document
        for document in materials["C-STUDENT"]["admissible_corpus"]["documents"]
        if document["title"].startswith("Regulamento versionado")
    )
    assert versioned["version_number"] == 2
    assert [chunk["content"] for chunk in versioned["chunks"]] == ["Versão nova do regulamento."]
    # Identidade e hashes por segmento, e o caso tal como está no ficheiro.
    bound = json.loads(pilot["bound"].read_text(encoding="utf-8"))
    expected = {case["case_id"]: case["expected_snapshot_id"] for case in bound["cases"]}
    for case_id, material in materials.items():
        assert material["case"]["expected_snapshot_id"] == expected[case_id]
        assert material["admissible_corpus"]["snapshot_id"] == expected[case_id]
        assert (material["case"]["family"], material["case"]["source_kind"]) == ("F01", "synthetic")
        for document in material["admissible_corpus"]["documents"]:
            for chunk in document["chunks"]:
                digest = hashlib.sha256(chunk["content"].encode()).hexdigest()
                assert chunk["content_sha256"] == digest
                UUID(chunk["chunk_id"])
        # Nenhuma saída de sistema, estimativa, ação ou juízo.
        assert not _keys(material) & FORBIDDEN_KEYS
    files = [path for path in out.rglob("*") if path.is_file()]
    everything = b"".join(path.read_bytes() for path in files)
    assert "Conteúdo alheio ao piloto".encode() not in everything
    assert "Versão antiga do regulamento".encode() not in everything
    # O manifesto identifica cada ficheiro, e a base fica como estava.
    manifest = json.loads((out / "annotation-manifest.json").read_text(encoding="utf-8"))
    for name, entry in manifest["files"].items():
        assert entry["sha256"] == hashlib.sha256((out / name).read_bytes()).hexdigest()
    assert manifest["institution"]["code"] == pilot["code"]
    assert manifest["cases_file"]["file_sha256"] == hashlib.sha256(
        pilot["bound"].read_bytes()
    ).hexdigest()
    assert manifest["corpus_inventory"]["frozen_sha256"] == hashlib.sha256(before[0]).hexdigest()
    assert _inventories(test_session_factory, pilot["institutions"]) == before
    # O terminal só recebe contagens.
    printed = capsys.readouterr()
    assert "prazo" not in (printed.out + printed.err).lower()
    assert json.loads(printed.out)["cases"] == 4


def test_the_supplied_inventory_must_be_the_current_state(
    pilot: dict[str, Any],
    tmp_path: Path,
    test_session_factory: sessionmaker[Session],
    capsys: pytest.CaptureFixture[str],
) -> None:
    pilot_inventory, other_inventory = _inventories(test_session_factory, pilot["institutions"])
    same = tmp_path / "inventory.json"
    same.write_bytes(pilot_inventory)
    other = tmp_path / "other.json"
    other.write_bytes(other_inventory)

    assert _export(pilot, tmp_path / "other-out", "--corpus-inventory", str(other)) == 5
    assert "inventory differs" in capsys.readouterr().err
    assert not (tmp_path / "other-out").exists()
    assert _export(pilot, tmp_path / "ok", "--corpus-inventory", str(same)) == 0
    manifest = json.loads((tmp_path / "ok" / "annotation-manifest.json").read_text("utf-8"))
    assert manifest["corpus_inventory"]["matches_supplied_file"] is True


def test_a_changed_corpus_no_longer_matches_the_fixed_snapshots(
    pilot: dict[str, Any],
    client: TestClient,
    tmp_path: Path,
    capsys: pytest.CaptureFixture[str],
) -> None:
    # Um documento acrescentado depois de fixar os snapshots muda o corpus admissível.
    _document(client, pilot["world"], "Acrescentado depois (sintético)", "Texto novo.")

    assert _export(pilot, tmp_path / "out") == 5
    assert "snapshot differs" in capsys.readouterr().err
    assert not (tmp_path / "out").exists()


def test_inputs_that_do_not_identify_the_pilot_are_refused(
    pilot: dict[str, Any], tmp_path: Path, capsys: pytest.CaptureFixture[str]
) -> None:
    argv = ["--cases", str(pilot["bound"]), "--institution-code", "OTHER-CODE"]
    assert pilot["main"]([*argv, "--output-dir", str(tmp_path / "a")]) == 3
    assert "institution differs" in capsys.readouterr().err

    unbound = json.loads(pilot["bound"].read_text(encoding="utf-8"))
    unbound["cases"][0]["expected_snapshot_id"] = None
    path = tmp_path / "unbound.json"
    path.write_text(json.dumps(unbound), encoding="utf-8")
    argv = ["--cases", str(path), "--institution-code", pilot["code"]]
    assert pilot["main"]([*argv, "--output-dir", str(tmp_path / "b")]) == 3
    assert "bind them first" in capsys.readouterr().err
    assert not (tmp_path / "a").exists() and not (tmp_path / "b").exists()


def test_the_export_reads_in_a_single_read_only_transaction(
    pilot: dict[str, Any], test_session_factory: sessionmaker[Session]
) -> None:
    from datetime import UTC, datetime

    from sqlalchemy import event, text
    from sqlalchemy.exc import DBAPIError

    from app.evaluation.policy_v1.annotation_material import build_annotation_package
    from app.evaluation.policy_v1.cases import EvaluationCaseSet

    data = pilot["bound"].read_bytes()
    statements: list[str] = []
    with test_session_factory() as db:
        engine = db.get_bind()

        def record(conn: Any, cursor: Any, statement: str, *args: Any) -> None:
            statements.append(statement)

        event.listen(engine, "before_cursor_execute", record)
        try:
            build_annotation_package(
                db,
                EvaluationCaseSet.model_validate(json.loads(data)),
                cases_data=data,
                institution_code=pilot["code"],
                supplied_inventory=None,
                snapshot_top_k=5,
                exported_at=datetime.now(UTC),
                export_git=(None, False),
            )
            # A mesma transação recusa qualquer escrita.
            with pytest.raises(DBAPIError, match="read-only"):
                db.execute(text("UPDATE institutions SET name = name"))
        finally:
            event.remove(engine, "before_cursor_execute", record)
            db.rollback()
    assert statements[0].startswith("SET TRANSACTION ISOLATION LEVEL REPEATABLE READ, READ ONLY")


def test_existing_material_is_never_overwritten(pilot: dict[str, Any], tmp_path: Path) -> None:
    out = tmp_path / "material"
    assert _export(pilot, out) == 0
    snapshot = {path: path.read_bytes() for path in out.rglob("*") if path.is_file()}

    assert _export(pilot, out) == 2
    assert {path: path.read_bytes() for path in out.rglob("*") if path.is_file()} == snapshot


def test_an_interrupted_export_leaves_nothing_and_can_be_repeated(
    pilot: dict[str, Any],
    tmp_path: Path,
    monkeypatch: pytest.MonkeyPatch,
    capsys: pytest.CaptureFixture[str],
) -> None:
    out = tmp_path / "exports" / "material"
    real_open = Path.open
    writes = 0

    def failing_open(self: Path, mode: str = "r", *args: Any, **kwargs: Any) -> Any:
        nonlocal writes
        if mode == "xb":
            writes += 1
            if writes == 3:
                raise OSError(28, "No space left on device")
        return real_open(self, mode, *args, **kwargs)

    with monkeypatch.context() as patched:
        patched.setattr(Path, "open", failing_open)
        assert _export(pilot, out) == 4
    assert "cannot write the package" in capsys.readouterr().err
    # Nem destino incompleto nem diretório temporário.
    assert list(out.parent.iterdir()) == []

    assert _export(pilot, out) == 0
    assert [path.name for path in out.parent.iterdir()] == ["material"]


def test_an_empty_output_directory_is_accepted(pilot: dict[str, Any], tmp_path: Path) -> None:
    out = tmp_path / "material"
    out.mkdir()

    assert _export(pilot, out) == 0
    assert (out / "annotation-manifest.json").is_file()


def test_the_reference_date_is_the_case_date_not_the_clock(
    pilot: dict[str, Any], tmp_path: Path
) -> None:
    out = tmp_path / "material"
    assert _export(pilot, out) == 0
    material = _materials(out)["C-STUDENT"]
    assert material["case"]["reference_date"] == REFERENCE
    assert date.fromisoformat(REFERENCE) != date.today()
