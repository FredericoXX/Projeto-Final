"""Pesquisa por disposição: acesso, vigência, substitutas e configurações sem índice."""

import json
import time
from concurrent.futures import ThreadPoolExecutor
from datetime import UTC, date, datetime
from functools import partial

import pytest
from fastapi.testclient import TestClient
from sqlalchemy import Engine, text

from app.core.config import settings
from app.core.timezone import local_date
from app.retrieval.provisions import ProvisionLexicalRetriever
from app.services import provision_search_service
from tests.evidence_support import (
    SEARCH,
    found,
    institution_of,
    link,
    patch,
    public_session,
    publish,
    search,
    source,
)
from tests.role_support import create_account_and_login
from tests.test_document_role_authorization import _world
from tests.test_evidence_api import CONFIG, QUERY

RULE = "A matrícula fictícia realiza-se no balcão de ensaio."
NEW_RULE = "O atendimento passa para o portal SUBSTITUTA_RESTRITA_731."


def test_same_question_depends_on_the_role_and_never_crosses_institutions(
    client: TestClient, caplog: pytest.LogCaptureFixture, monkeypatch: pytest.MonkeyPatch
) -> None:
    caplog.set_level("DEBUG")
    admin, manager = _world(client)
    student, _ = create_account_and_login(client, admin, role="student")
    staff, _ = create_account_and_login(client, admin, role="staff")
    _, other = _world(client)
    _, open_rule = source(client, manager, RULE)
    _, internal = source(client, manager, RULE + " MARCADOR_INTERNO_137", roles=("staff",))
    _, foreign = source(client, other, RULE + " MARCADOR_ALHEIO_911")
    publish(client, manager, [open_rule, internal])
    publish(client, other, [foreign])

    # A autorização antecede a pesquisa: o índice só recebe o que pode ser lido.
    received: list[set[str]] = []
    original = ProvisionLexicalRetriever.__init__

    def spy(self, configuration_id, provision_ids) -> None:
        received.append({str(i) for i in provision_ids})
        original(self, configuration_id, provision_ids)

    monkeypatch.setattr(ProvisionLexicalRetriever, "__init__", spy)
    assert set(found(search(client, staff, "matrícula balcão"))) == {open_rule, internal}
    for_student = search(client, student, "matrícula balcão")
    assert set(found(for_student)) == {open_rule}
    assert received == [{open_rule, internal}, {open_rule}]
    by_marker = search(client, student, "MARCADOR_INTERNO_137")
    assert by_marker["results"] == []
    assert set(found(search(client, other, "matrícula balcão"))) == {foreign}
    assert "Lexical retrieval" in caplog.text
    for hidden in ("MARCADOR_INTERNO_137", "MARCADOR_ALHEIO_911", internal, foreign):
        assert hidden not in json.dumps([for_student, by_marker]) + caplog.text
    assert "access_roles" not in json.dumps(for_student)
    assert "is_public" not in json.dumps(for_student)
    assert client.post(SEARCH, json={"query": "matrícula"}).status_code == 401


def test_validity_is_reported_at_each_boundary_and_never_excludes(client: TestClient) -> None:
    _, manager = _world(client)
    _, bounded = source(
        client, manager, RULE, effective_from="2026-09-10", effective_until="2026-09-20"
    )
    _, undated = source(
        client, manager, "Artigo 1.º\nA matrícula fictícia exige balcão.", instrument="regulation"
    )
    publish(client, manager, [bounded, undated])
    for day, status, reason in (
        ("2026-09-09", "not_in_effect", "before_start"),
        ("2026-09-10", "applicable", "in_effect"),
        ("2026-09-20", "applicable", "in_effect"),
        ("2026-09-21", "not_in_effect", "after_end"),
    ):
        report = search(client, manager, "matrícula balcão", reference_date=day)
        rows = found(report)
        assert report["reference_date"] == day
        assert (rows[bounded]["validity"]["status"], rows[bounded]["validity"]["reason"]) == (
            status,
            reason,
        )
        assert rows[undated]["validity"]["reason"] == "unknown_start"


def test_visible_successors_are_added_in_chain(client: TestClient) -> None:
    _, manager = _world(client)
    _, first = source(client, manager, RULE)
    _, second = source(client, manager, "Segunda redação sem termos comuns.")
    _, third = source(client, manager, "Terceira versão com outro conteúdo.")
    _, unrelated = source(client, manager, "Horário fictício da biblioteca.")
    publish(
        client,
        manager,
        [first, second, third, unrelated],
        [link(second, first), link(third, second, "amends")],
    )
    report = search(
        client, manager, "matrícula balcão", reference_date="2026-10-01", top_k=1
    )
    rows = found(report)
    assert list(rows) == [first, second, third]
    assert [r["origin"] for r in report["results"]] == ["match", "related", "related"]
    assert rows[first]["validity"] == {
        "status": "not_in_effect",
        "reason": "documented_replacement",
        "missing_facts": [],
        "replaced_by": [second],
    }
    assert rows[second]["provision"]["text"] == "Segunda redação sem termos comuns."
    assert rows[second]["score"] is None and rows[first]["score"] > 0
    assert len(report["relations"]) == 2


def test_long_article_is_returned_once_and_whole(client: TestClient, test_engine: Engine) -> None:
    _, manager = _world(client)
    body = "\n".join(
        f"{n} - A matrícula fictícia número {n} decorre no balcão de ensaio, com registo próprio."
        for n in range(1, 61)
    )
    _, article = source(
        client,
        manager,
        "Artigo 7.º\n" + body,
        instrument="regulation",
        effective_from="2026-01-01",
    )
    others = [source(client, manager, f"{RULE} Caso {n}.")[1] for n in range(3)]
    publish(client, manager, [article, *others])
    with test_engine.connect() as conn:
        pieces = conn.execute(
            text("SELECT count(*) FROM provision_fragments WHERE provision_id = :id"),
            {"id": article},
        ).scalar_one()
    assert pieces > 1
    rows = found(search(client, manager, "matrícula balcão ensaio", top_k=4))
    # Os vários fragmentos do artigo não ocupam o lugar das outras disposições.
    assert set(rows) == {article, *others}
    provision = rows[article]["provision"]
    assert "número 1 decorre" in provision["text"] and "número 60 decorre" in provision["text"]
    assert provision["locator"] and provision["file_pages"] == [1]
    assert provision["version_number"] == 1 and provision["title"] == "Documento fictício"


def test_accented_plural_uses_the_current_lexical_method(client: TestClient) -> None:
    _, manager = _world(client)
    _, rule = source(client, manager, "A classificação fictícia é afixada.")
    publish(client, manager, [rule])
    assert rule in found(search(client, manager, "classificações"))
    assert search(client, manager, "xilofone")["results"] == []


@pytest.mark.parametrize("surface", ["search", "evaluate"])
def test_restricted_replacement_is_neutral(
    client: TestClient,
    caplog: pytest.LogCaptureFixture,
    surface: str,
) -> None:
    caplog.set_level("DEBUG")
    admin, manager = _world(client)
    student, _ = create_account_and_login(client, admin, role="student")
    staff, _ = create_account_and_login(client, admin, role="staff")
    _, old = source(client, manager, RULE)
    # Termo de comparação: a mesma norma com prova por verificar, sem substituta.
    # A quebra final distingue os ficheiros, porque um carregamento repetido é recusado.
    _, doubtful = source(client, manager, RULE + "\n", unverified=True)
    hidden_doc, hidden = source(client, manager, NEW_RULE, roles=("staff",))
    publish(client, manager, [old, doubtful, hidden], [link(hidden, old)])
    caplog.clear()

    def ask(headers: dict[str, str], day: str) -> tuple[dict[str, dict], str]:
        if surface == "search":
            report = search(client, headers, "matrícula balcão", reference_date=day)
            return found(report), json.dumps(report)
        response = client.post(
            CONFIG + "/1/evaluate", headers=headers, json={"reference_date": day}
        )
        assert response.status_code == 200, response.text
        body = response.json()
        rows = {
            p["id"]: {"provision": p, "validity": body["validity"][p["id"]]}
            for p in body["provisions"]
        }
        return rows, response.text

    before, _ = ask(student, "2026-09-14")
    assert before[old]["validity"]["status"] == "applicable"
    on_the_day, raw = ask(student, "2026-09-15")
    assert on_the_day[old]["validity"] == {
        "status": "unverified",
        "reason": "unverified_evidence",
        "missing_facts": [],
        "replaced_by": [],
    }

    def comparable(row: dict) -> dict:
        own = {"id", "document_id", "version_id"}
        provision = {k: v for k, v in row["provision"].items() if k not in own}
        return {"provision": provision, "validity": row["validity"]}

    # Indistinguível de uma norma cuja prova está apenas por verificar.
    assert comparable(on_the_day[old]) == comparable(on_the_day[doubtful])
    assert surface == "evaluate" or "Lexical retrieval" in caplog.text
    for marker in (hidden, hidden_doc, "SUBSTITUTA_RESTRITA_731"):
        assert marker not in raw + caplog.text

    authorized, _ = ask(staff, "2026-09-15")
    assert authorized[old]["validity"]["reason"] == "documented_replacement"
    assert authorized[old]["validity"]["replaced_by"] == [hidden]
    assert hidden in authorized
    assert patch(client, manager, hidden_doc, access_roles=["admin"]).status_code == 200
    revoked, raw = ask(staff, "2026-09-15")
    assert revoked == on_the_day and hidden not in raw


def test_revocation_applies_at_once_to_published_versions(client: TestClient) -> None:
    admin, manager = _world(client)
    student, _ = create_account_and_login(client, admin, role="student")
    document, rule = source(client, manager, RULE)
    publish(client, manager, [rule])
    assert rule in found(search(client, student, "matrícula"))
    assert patch(client, manager, document, access_roles=["staff"]).status_code == 200
    assert search(client, student, "matrícula")["results"] == []
    # Alargar o acesso no documento também não altera a permissão publicada.
    assert patch(client, manager, document, access_roles=[]).status_code == 200
    assert rule in found(search(client, student, "matrícula"))
    assert patch(client, manager, document, is_active=False).status_code == 200
    assert search(client, student, "matrícula")["results"] == []


@pytest.mark.parametrize("audience", ["student", "public"])
def test_search_waits_for_a_revocation_in_progress(
    client: TestClient, test_engine: Engine, monkeypatch: pytest.MonkeyPatch, audience: str
) -> None:
    admin, manager = _world(client)
    headers, _ = create_account_and_login(client, admin, role="student")
    document, rule = source(client, manager, RULE, public=audience == "public")
    publish(client, manager, [rule])
    if audience == "public":
        tenant = institution_of(client, manager, document)
        monkeypatch.setattr(settings, "public_institution_id", tenant)
        headers = public_session(client)
    assert rule in found(search(client, headers, "matrícula"))

    waiting = text("""
        SELECT count(*) FROM pg_stat_activity
        WHERE datname = current_database() AND wait_event_type = 'Lock'
    """)
    revoke = text("""
        UPDATE documents SET is_public = false, access_roles = ARRAY['staff'] WHERE id = :id
    """)
    with ThreadPoolExecutor(1) as pool:
        with test_engine.connect() as conn:
            conn.execute(revoke, {"id": document})
            pending = pool.submit(search, client, headers, "matrícula")
            deadline = time.monotonic() + 10
            blocked = False
            while not blocked and not pending.done() and time.monotonic() < deadline:
                with test_engine.connect() as observer:
                    blocked = observer.execute(waiting).scalar_one() > 0
                time.sleep(0.02)
            conn.commit()
        assert blocked, "A pesquisa não esperou pela revogação em curso."
        assert pending.result(timeout=10)["results"] == []


@pytest.mark.parametrize("kind", ["amends", "refers_to"])
def test_restricted_priority_leaves_the_visible_rule_unverified(
    client: TestClient, kind: str
) -> None:
    admin, manager = _world(client)
    student, _ = create_account_and_login(client, admin, role="student")
    staff, _ = create_account_and_login(client, admin, role="staff")
    _, old = source(client, manager, RULE)
    _, hidden = source(client, manager, NEW_RULE, roles=("staff",))
    relation = link(hidden, old, kind) | ({"prevails": hidden} if kind == "refers_to" else {})
    publish(client, manager, [old, hidden], [relation])

    def ask(headers: dict[str, str], day: str) -> dict:
        response = client.post(
            CONFIG + "/1/evaluate", headers=headers, json={"reference_date": day}
        )
        assert response.status_code == 200, response.text
        return response.json()

    assert ask(student, "2026-09-14")["validity"][old]["status"] == "applicable"
    report = ask(student, "2026-09-15")
    assert report["validity"][old]["status"] == "unverified"
    assert report["validity"][old]["reason"] == "unverified_evidence"
    assert hidden not in json.dumps(report)
    found_rule = found(search(client, student, "matrícula", reference_date="2026-09-15"))[old]
    assert found_rule["validity"] == report["validity"][old]
    assert ask(staff, "2026-09-15")["precedence"]["prevails"] == hidden


@pytest.mark.parametrize("surface", ["search", "evaluate"])
def test_restricted_change_outside_the_request_keeps_the_rule_applicable(
    client: TestClient, surface: str
) -> None:
    admin, manager = _world(client)
    student, _ = create_account_and_login(client, admin, role="student")
    staff, _ = create_account_and_login(client, admin, role="staff")
    _, old = source(client, manager, RULE)
    _, hidden = source(client, manager, NEW_RULE, roles=("staff",), scope={"phase": "1"})
    publish(client, manager, [old, hidden], [link(hidden, old, "amends")])

    def status(headers: dict[str, str], **facts: str) -> str:
        fields = {"reference_date": "2026-10-01", "facts": facts}
        if surface == "search":
            report = search(client, headers, "matrícula balcão", **fields)
            state = found(report)[old]["validity"]
        else:
            response = client.post(CONFIG + "/1/evaluate", headers=headers, json=fields)
            assert response.status_code == 200, response.text
            report = response.json()
            state = report["validity"][old]
        assert headers is staff or hidden not in json.dumps(report)
        return state["status"]

    assert status(student, phase="3") == "applicable"
    assert status(student, phase="1") == "unverified"
    # Sem o facto, não se pode afastar a alteração.
    assert status(student) == "unverified"
    assert {status(staff, phase=p) for p in ("1", "3")} == {"applicable"}


def test_restricted_proof_prevents_a_false_single_service(client: TestClient) -> None:
    admin, manager = _world(client)
    student, _ = create_account_and_login(client, admin, role="student")
    staff, _ = create_account_and_login(client, admin, role="staff")
    _, first = source(client, manager, "O serviço fictício A trata da matrícula.")
    _, second = source(client, manager, "O serviço RESERVADO_418 trata.", roles=("staff",))
    services = [
        {
            "service_id": name,
            "name": name,
            "intervention_kind": "act",
            "matter": "enrollment",
            "source_provision": proof,
            "status": "documented",
        }
        for name, proof in (("open_desk", first), ("hidden_desk", second))
    ]
    publish(client, manager, [first, second], services=services)
    publish(client, manager, [first, second], services=services[1:])
    question = {"reference_date": "2026-10-01", "matter": "enrollment", "interventions": ["act"]}

    def ask(headers: dict[str, str], version: int) -> tuple[dict, str]:
        response = client.post(f"{CONFIG}/{version}/evaluate", headers=headers, json=question)
        assert response.status_code == 200, response.text
        return response.json()["competence"], response.text

    partial_view, raw = ask(student, 1)
    only_hidden, other_raw = ask(student, 2)
    assert only_hidden["status"] == "not_documented" and only_hidden["proofs"] == []
    # A dúvida, a restrição e a ausência de prova são indistinguíveis.
    publish(client, manager, [first, second])
    assert partial_view == only_hidden == ask(student, 3)[0]
    for marker in ("hidden_desk", "RESERVADO_418", second):
        assert marker not in raw + other_raw
    assert ask(staff, 1)[0]["status"] == "documented_several_services"
    assert ask(staff, 2)[0]["services"] == ["hidden_desk"]


@pytest.mark.parametrize("kind", ["amends", "replaces"])
def test_inactive_change_to_an_undated_proof_prevents_a_false_single_service(
    client: TestClient, kind: str
) -> None:
    admin, manager = _world(client)
    student, _ = create_account_and_login(client, admin, role="student")
    staff, _ = create_account_and_login(client, admin, role="staff")
    _, first = source(client, manager, "O serviço fictício A trata da matrícula.")
    _, undated = source(
        client,
        manager,
        "Artigo 1.º\nO serviço fictício B trata da matrícula.",
        instrument="regulation",
        published_on=None,
    )
    document, change = source(client, manager, "ALTERACAO_INATIVA_552 ao regulamento.")
    services = [
        {
            "service_id": name,
            "name": name,
            "intervention_kind": "act",
            "matter": "enrollment",
            "source_provision": proof,
            "status": "documented",
        }
        for name, proof in (("desk_a", first), ("desk_b", undated))
    ]
    publish(client, manager, [first, undated, change], services=services)
    publish(client, manager, [first, undated, change], [link(change, undated, kind)], services)
    publish(client, manager, [first, undated, change])
    assert patch(client, manager, document, is_active=False).status_code == 200
    question = {"reference_date": "2026-10-01", "matter": "enrollment", "interventions": ["act"]}

    for headers in (manager, staff, student):
        competence = []
        for version in (1, 2, 3):
            response = client.post(f"{CONFIG}/{version}/evaluate", headers=headers, json=question)
            assert response.status_code == 200, response.text
            assert change not in response.text and "ALTERACAO_INATIVA_552" not in response.text
            competence.append(response.json()["competence"])
        assert competence[0]["services"] == ["desk_a", "desk_b"]
        assert competence[1]["status"] == "not_documented"
        # Igual, em todos os campos, à ausência de prova.
        assert competence[1] == competence[2]


def test_configuration_without_fragments_is_reported_until_republished(
    client: TestClient, test_engine: Engine
) -> None:
    _, manager = _world(client)
    document, rule = source(client, manager, RULE)
    _, second = source(client, manager, "Segunda redação fictícia.")
    unavailable = client.post(SEARCH, headers=manager, json={"query": "matrícula"})
    assert unavailable.status_code == 503
    publish(client, manager, [rule, second], [link(second, rule)])
    assert rule in found(search(client, manager, "matrícula"))
    # Reproduz uma versão publicada antes da Fase 2: sem fragmentos e sem is_public.
    with test_engine.begin() as conn:
        conn.execute(
            text("""
                INSERT INTO evidence_configurations (id, institution_id, published_by, version,
                    material_facts, max_alternatives, provisions)
                SELECT gen_random_uuid(), institution_id, published_by, 2, material_facts,
                    max_alternatives,
                    (SELECT jsonb_agg(p - 'is_public') FROM jsonb_array_elements(provisions) p)
                FROM evidence_configurations WHERE institution_id = :tenant
            """),
            {"tenant": institution_of(client, manager, document)},
        )
    # A versão 1 tem fragmentos, mas deixou de ser a atual: não é usada em seu lugar.
    pending = client.post(SEARCH, headers=manager, json={"query": "matrícula"})
    assert (pending.status_code, pending.json()) == (503, unavailable.json())
    evaluation = client.post(CONFIG + "/2/evaluate", headers=manager, json=QUERY)
    assert evaluation.status_code == 200, evaluation.text

    # Procedimento documentado em docs/provision-review.md.
    previous = client.get(CONFIG + "/1", headers=manager).json()
    body = {
        key: previous[key]
        for key in ("relations", "services", "material_facts", "max_alternatives")
    } | {"provision_ids": [p["id"] for p in previous["provisions"]]}
    republished = client.post(CONFIG, headers=manager, json=body)
    assert republished.status_code == 201 and republished.json()["version"] == 3
    report = search(client, manager, "matrícula")
    assert report["configuration_version"] == 3 and rule in found(report)
    assert client.get(CONFIG + "/1", headers=manager).json() == previous


def test_only_an_effective_refusal_is_recorded_without_the_resource(
    client: TestClient, test_engine: Engine
) -> None:
    admin, manager = _world(client)
    student, student_id = create_account_and_login(client, admin, role="student")
    _, rule = source(client, manager, RULE)
    document, hidden = source(client, manager, NEW_RULE, roles=("staff",))
    publish(client, manager, [rule, hidden])
    url = CONFIG + "/1/evaluate"
    unknown = "00000000-0000-4000-8000-000000000001"

    def refusals() -> list[dict]:
        with test_engine.connect() as conn:
            rows = conn.execute(text("SELECT * FROM access_refusals")).mappings()
            return [{k: str(v) for k, v in row.items()} for row in rows]

    missing = client.post(url, headers=student, json=QUERY | {"provision_ids": [unknown]})
    search(client, student, "portal")
    assert client.post(url, headers=student, json=QUERY).status_code == 200
    assert refusals() == []
    denied = client.post(url, headers=student, json=QUERY | {"provision_ids": [hidden]})
    assert (denied.status_code, denied.json()) == (missing.status_code, missing.json())
    (row,) = refusals()
    assert (row["user_id"], row["role"]) == (student_id, "student")
    assert (row["operation"], row["ground"]) == ("evidence_evaluate", "source_not_authorized")
    assert not {hidden, document} & set(row.values())


def test_an_inactive_source_is_not_an_access_refusal(
    client: TestClient, test_engine: Engine
) -> None:
    admin, manager = _world(client)
    student, _ = create_account_and_login(client, admin, role="student")
    _, rule = source(client, manager, RULE)
    document, retired = source(client, manager, NEW_RULE, roles=("staff",))
    publish(client, manager, [rule, retired])
    assert patch(client, manager, document, is_active=False).status_code == 200
    for headers in (manager, student):
        response = client.post(
            CONFIG + "/1/evaluate", headers=headers, json=QUERY | {"provision_ids": [retired]}
        )
        assert response.status_code == 404
    with test_engine.connect() as conn:
        assert conn.execute(text("SELECT count(*) FROM access_refusals")).scalar_one() == 0


def test_local_midnight_changes_the_reference_date() -> None:
    before = datetime(2026, 10, 1, 0, 59, 59, tzinfo=UTC)
    midnight = datetime(2026, 10, 1, 1, 0, tzinfo=UTC)
    assert local_date("Atlantic/Cape_Verde", before) == date(2026, 9, 30)
    assert local_date("Atlantic/Cape_Verde", midnight) == date(2026, 10, 1)
    assert local_date("UTC", before) == date(2026, 10, 1)


def test_search_uses_the_timezone_of_the_institution(
    client: TestClient, monkeypatch: pytest.MonkeyPatch
) -> None:
    admin, manager = _world(client)
    document, rule = source(client, manager, RULE, effective_from="2026-10-01")
    publish(client, manager, [rule])
    url = f"/api/v1/institutions/{institution_of(client, manager, document)}"
    assert client.get(url, headers=admin).json()["timezone"] == "UTC"
    for invalid in ("Cabo Verde", "", None):
        assert client.patch(url, headers=admin, json={"timezone": invalid}).status_code == 422

    def at(minute: int) -> dict:
        now = datetime(2026, 10, 1, minute // 60, minute % 60, tzinfo=UTC)
        monkeypatch.setattr(provision_search_service, "local_date", partial(local_date, now=now))
        return search(client, manager, "matrícula")

    assert at(59)["reference_date"] == "2026-10-01"
    changed = client.patch(url, headers=admin, json={"timezone": "Atlantic/Cape_Verde"})
    assert changed.status_code == 200 and changed.json()["timezone"] == "Atlantic/Cape_Verde"
    eve, day = at(59), at(60)
    assert (eve["reference_date"], day["reference_date"]) == ("2026-09-30", "2026-10-01")
    assert found(eve)[rule]["validity"]["reason"] == "before_start"
    assert found(day)[rule]["validity"]["status"] == "applicable"
