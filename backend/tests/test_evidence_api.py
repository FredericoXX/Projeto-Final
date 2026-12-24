"""T12–T13. Percurso HTTP completo sobre fontes sintéticas."""

from uuid import uuid4

from fastapi.testclient import TestClient

from tests.role_support import create_account_and_login
from tests.test_document_role_authorization import _world

ROOT = "/api/v1/evidence"
CONFIG = ROOT + "/configurations"
DOCS = "/api/v1/documents"
QUERY = {"reference_date": "2026-10-01", "interventions": ["act"], "matter": "registration"}


def _version(
    client: TestClient,
    manager: dict[str, str],
    content: str,
    roles: list[str],
    instrument: str = "notice",
) -> tuple[str, str, list]:
    doc = client.post(
        DOCS,
        headers=manager,
        json={"title": "Documento fictício", "official_source": True, "access_roles": roles},
    )
    assert doc.status_code == 201, doc.text
    document = doc.json()["id"]
    upload = client.post(
        f"{DOCS}/{document}/versions",
        headers=manager,
        files={"file": ("example.txt", content.encode(), "text/plain")},
    )
    assert upload.status_code == 201, upload.text
    version = upload.json()["id"]
    saved = client.put(
        f"{ROOT}/documents/{document}/instrument",
        headers=manager,
        json={
            "instrument_type": instrument,
            "issuing_body": "Entidade fictícia",
            "authority_status": "documented",
            "authority_source": "Mandato sintético",
        },
    )
    assert saved.status_code == 200, saved.text
    path = f"{ROOT}/versions/{version}"
    proposals = client.get(path + "/proposals", headers=manager)
    assert proposals.status_code == 200, proposals.text
    assert proposals.json()["strategy"] == "provision_v1"
    assert client.get(path + "/provisions", headers=manager).json() == []
    return document, path, proposals.json()["proposals"]


def _register(client: TestClient, manager: dict[str, str], content: str, roles: list[str]) -> str:
    _, path, proposals = _version(client, manager, content, roles)
    data = proposals[0]["data"] | {"published_on": "2026-09-01"}
    row = client.post(path + "/provisions", headers=manager, json={"data": data, "confirm": True})
    assert row.status_code == 201, row.text
    return row.json()["id"]


def _payload(ids: list[str]) -> dict:
    return dict(
        provision_ids=ids,
        material_facts=["phase", "group"],
        services=[
            {
                "service_id": "desk",
                "name": "Gabinete fictício",
                "email": "desk@example.org",
                "intervention_kind": "act",
                "matter": "registration",
                "source_provision": ids[-1],
                "status": "documented",
                "routing_limits": "Atendimento local",
            }
        ],
    )


def test_t12_review_confirmation_atomic_publication_and_history(client: TestClient) -> None:
    admin, manager = _world(client)
    doc, path, proposals = _version(client, manager, "Atendimento de 1 a 3 de setembro.", [])
    data = proposals[0]["data"] | {"published_on": "2026-09-01", "printed_pages": [42]}
    created = client.post(path + "/provisions", headers=manager, json={"data": data})
    assert created.status_code == 201, created.text
    draft = created.json()
    assert draft["evidence_status"] == "draft" and draft["confirmed_by"] is None
    payload = _payload([draft["id"]])
    assert client.post(CONFIG, headers=manager, json=payload).status_code == 409
    assert client.get(CONFIG, headers=manager).json() == []
    endpoint = path + "/provisions/" + draft["id"]
    confirmed = client.put(endpoint, headers=manager, json=dict(data=data, confirm=True))
    assert confirmed.status_code == 200, confirmed.text
    assert confirmed.json()["confirmed_by"] and confirmed.json()["confirmed_at"]
    assert confirmed.json()["file_pages"] == [1]
    assert client.post(CONFIG, headers=admin, json=payload).status_code == 403
    saved = client.post(CONFIG, headers=manager, json=payload)
    assert saved.status_code == 201 and saved.json()["version"] == 1, saved.text
    view = client.get(CONFIG + "/1", headers=manager).json()
    assert view["material_facts"] == ["phase", "group"] and view["max_alternatives"] == 3
    assert view["provisions"][0]["printed_pages"] == [42]
    old = client.post(CONFIG + "/1/evaluate", headers=manager, json=QUERY)
    assert old.status_code == 200, old.text
    assert old.json()["competence"]["status"] == "documented_one_service"
    assert (
        client.get(f"{ROOT}/documents/{doc}/instrument", headers=manager).json()["authority_status"]
        == "documented"
    )
    data.update(text="Texto revisto", effective_until="2026-09-30")
    updated = client.put(endpoint, headers=manager, json=dict(data=data, confirm=True))
    assert updated.status_code == 200
    payload["relations"] = [
        dict(
            from_provision=draft["id"],
            external_instrument="Lei 3",
            relation_type="refers_to",
            status="unverified",
        )
    ]
    payload["services"] = []
    payload["max_alternatives"] = 2
    assert client.post(CONFIG, headers=manager, json=payload).json()["version"] == 2
    new = client.post(CONFIG + "/2/evaluate", headers=manager, json=QUERY).json()
    assert new["validity"][draft["id"]]["status"] == "not_in_effect"
    assert new["competence"]["status"] == "not_documented"
    assert new["relations"][0]["external_instrument"] == "Lei 3" and old.json()["relations"] == []
    assert client.post(CONFIG + "/1/evaluate", headers=manager, json=QUERY).json() == old.json()
    assert client.get(CONFIG + "/1", headers=manager).json() == view
    assert client.delete(DOCS + "/" + doc, headers=manager).status_code == 409
    version = path.split("/")[-1]
    assert (
        client.post(f"{DOCS}/{doc}/versions/{version}/reprocess", headers=manager).status_code
        == 409
    )


def test_t13_isolation_including_indirect_references_and_revocation(client: TestClient) -> None:
    admin, manager = _world(client)
    student, _ = create_account_and_login(client, admin, role="student")
    staff, _ = create_account_and_login(client, admin, role="staff")
    _, other = _world(client)
    public = _register(client, manager, "Calendário de atendimento fictício.", [])
    hidden = _register(client, manager, "MARCADOR_INTERNO_137", ["staff"])
    payload = _payload([public, hidden])
    payload["relations"] = [
        dict(
            from_provision=hidden,
            to_provision=public,
            relation_type="amends",
            stated_in=hidden,
            status="documented",
            effective_from="2026-09-15",
        )
    ]
    payload["services"][0]["name"] = "SERVICO_RESTRITO"
    assert client.post(CONFIG, headers=other, json=payload).status_code == 404
    assert client.post(CONFIG, headers=student, json=payload).status_code == 403
    assert (
        client.post(
            CONFIG, headers=manager, json=payload | {"institution_id": str(uuid4())}
        ).status_code
        == 422
    )
    assert client.post(CONFIG, headers=manager, json=payload).status_code == 201
    assert client.get(CONFIG + "/1", headers=other).status_code == 404
    assert client.get(CONFIG + "/1", headers=student).status_code == 403
    url = CONFIG + "/1/evaluate"
    assert client.post(url, json=QUERY).status_code == 401
    assert client.post(url, headers=other, json=QUERY).status_code == 404
    for marker in (hidden, str(uuid4())):
        denied = client.post(url, headers=student, json=QUERY | {"provision_ids": [marker]})
        assert denied.status_code == 404 and marker not in denied.text
    for_student = client.post(url, headers=student, json=QUERY)
    assert for_student.status_code == 200
    assert all(
        x not in for_student.text for x in (hidden, "MARCADOR_INTERNO_137", "SERVICO_RESTRITO")
    )
    assert for_student.json()["relations"] == []
    assert "confirmed_by" not in for_student.text and "access_roles" not in for_student.text
    assert for_student.json()["competence"]["status"] == "not_documented"
    for_staff = client.post(url, headers=staff, json=QUERY)
    assert "MARCADOR_INTERNO_137" in for_staff.text
    assert for_staff.json()["precedence"]["prevails"] == hidden
    assert for_staff.json()["competence"]["services"] == ["desk"]
    doc = next(p["document_id"] for p in for_staff.json()["provisions"] if p["id"] == hidden)
    assert (
        client.patch(f"{DOCS}/{doc}", headers=manager, json={"access_roles": ["admin"]}).status_code
        == 200
    )
    assert client.post(url, headers=staff, json=QUERY).json() == for_student.json()


def test_t3_confirmed_text_without_effective_date_and_missing_proof(client: TestClient) -> None:
    _, manager = _world(client)
    _, path, proposals = _version(
        client,
        manager,
        "\n".join(f"Artigo {n}.º\nCompetência fictícia {n}." for n in range(1, 21)),
        [],
        "regulation",
    )
    assert len(proposals) == 20
    for proposal in proposals:
        response = client.post(
            path + "/provisions",
            headers=manager,
            json={"data": proposal["data"] | {"published_on": "2026-08-01"}, "confirm": True},
        )
        assert response.status_code == 201, response.text
        assert response.json()["evidence_status"] == "unverified"
    rows = client.get(path + "/provisions", headers=manager).json()
    assert len(rows) == 20
    payload = _payload([p["id"] for p in rows])
    invalid = _payload([str(uuid4())])
    assert (
        client.post(
            CONFIG, headers=manager, json=payload | {"services": invalid["services"]}
        ).status_code
        == 422
    )
    assert client.post(CONFIG, headers=manager, json=payload).status_code == 201
    report = client.post(CONFIG + "/1/evaluate", headers=manager, json=QUERY).json()
    assert all(v["status"] == "unverified" for v in report["validity"].values())
    assert report["competence"]["reservations"] == [rows[-1]["id"]]


def test_source_span_and_parent_must_belong_to_the_same_version(client: TestClient) -> None:
    _, manager = _world(client)
    foreign = _register(client, manager, "Exemplo externo.", [])
    _, path, proposals = _version(client, manager, "Artigo 1.º\nAmostra.", [], "law")
    data = proposals[0]["data"]
    url = path + "/provisions"
    assert (
        client.post(
            url, headers=manager, json={"data": data | {"introduced_by": foreign}}
        ).status_code
        == 404
    )
    for bad in ([[1, 0]], [[0, 999999]], [[0, 3], [2, 5]]):
        assert (
            client.post(
                url, headers=manager, json={"data": data | {"source_span": bad}}
            ).status_code
            == 422
        )
