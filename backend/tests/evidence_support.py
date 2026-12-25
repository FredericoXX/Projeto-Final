"""Fontes fictícias registadas e publicadas pela API, para os testes da pesquisa."""

from fastapi.testclient import TestClient
from httpx import Response

from tests.test_evidence_api import CONFIG, DOCS, ROOT, _version

SEARCH = ROOT + "/search"
PUBLIC_SEARCH = "/api/v1/public/search"
PUBLIC_SESSIONS = "/api/v1/public/sessions"


def source(
    client: TestClient,
    manager: dict[str, str],
    text: str,
    *,
    roles: tuple[str, ...] = (),
    public: bool = False,
    instrument: str = "notice",
    unverified: bool = False,
    **fields: object,
) -> tuple[str, str]:
    """Devolve (documento, disposição confirmada)."""
    document, path, proposals = _version(client, manager, text, list(roles), instrument)
    if public:
        assert patch(client, manager, document, is_public=True).status_code == 200
    data = proposals[0]["data"] | {"published_on": "2026-01-01"} | fields
    row = client.post(
        path + "/provisions",
        headers=manager,
        json={"data": data, "confirm": True, "unverified": unverified},
    )
    assert row.status_code == 201, row.text
    return document, row.json()["id"]


def patch(client: TestClient, manager: dict[str, str], document: str, **fields) -> Response:
    return client.patch(f"{DOCS}/{document}", headers=manager, json=fields)


def link(new: str, old: str, kind: str = "replaces", since: str = "2026-09-15") -> dict:
    return {
        "relation_type": kind,
        "from_provision": new,
        "to_provision": old,
        "stated_in": new,
        "status": "documented",
        "effective_from": since,
    }


def publish(
    client: TestClient,
    manager: dict[str, str],
    ids: list[str],
    relations: list[dict] | None = None,
    services: list[dict] | None = None,
) -> int:
    response = client.post(
        CONFIG,
        headers=manager,
        json={
            "provision_ids": ids,
            "relations": relations or [],
            "services": services or [],
            "material_facts": [],
        },
    )
    assert response.status_code == 201, response.text
    return response.json()["version"]


def search(client: TestClient, headers: dict[str, str], query: str, **fields) -> dict:
    url = PUBLIC_SEARCH if "X-Public-Session" in headers else SEARCH
    response = client.post(url, headers=headers, json={"query": query} | fields)
    assert response.status_code == 200, response.text
    return response.json()


def found(report: dict) -> dict[str, dict]:
    """Resultados por disposição, exigindo que nenhuma se repita."""
    results = {row["provision"]["id"]: row for row in report["results"]}
    assert len(results) == len(report["results"])
    return results


def public_session(client: TestClient) -> dict[str, str]:
    response = client.post(PUBLIC_SESSIONS)
    assert response.status_code == 201, response.text
    return {"X-Public-Session": response.json()["token"]}


def institution_of(client: TestClient, manager: dict[str, str], document: str) -> str:
    return client.get(f"{DOCS}/{document}", headers=manager).json()["institution_id"]
