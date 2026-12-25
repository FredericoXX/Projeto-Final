"""Sessão pública e disposições consultáveis sem conta."""

import hashlib
import json

import pytest
from fastapi.testclient import TestClient
from sqlalchemy import Engine, text
from sqlalchemy.exc import IntegrityError

from app.core.config import Settings, settings
from tests.evidence_support import (
    PUBLIC_SEARCH,
    PUBLIC_SESSIONS,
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
from tests.test_document_role_authorization import _world
from tests.test_evidence_api import DOCS

RULE = "A matrícula fictícia realiza-se no balcão de ensaio."


def _serve(monkeypatch: pytest.MonkeyPatch, institution: str | None) -> None:
    monkeypatch.setattr(settings, "public_institution_id", institution)


def test_public_sees_only_what_is_marked_public(
    client: TestClient, monkeypatch: pytest.MonkeyPatch, caplog: pytest.LogCaptureFixture
) -> None:
    caplog.set_level("DEBUG")
    _, manager = _world(client)
    _, other = _world(client)
    document, visible = source(client, manager, RULE, public=True)
    _, unmarked = source(client, manager, RULE + " SEM_MARCA_214")
    _, internal = source(client, manager, RULE + " INTERNO_215", roles=("staff",))
    _, foreign = source(client, other, RULE + " ALHEIO_216", public=True)
    # Uma substituta interna deixa a norma pública por verificar, sem a revelar.
    publish(client, manager, [visible, unmarked, internal], [link(unmarked, visible)])
    publish(client, other, [foreign])
    _serve(monkeypatch, institution_of(client, manager, document))
    session = public_session(client)

    report = search(client, session, "matrícula balcão")
    rows = found(report)
    assert set(rows) == {visible} and report["relations"] == []
    assert rows[visible]["validity"]["reason"] == "unverified_evidence"
    assert rows[visible]["validity"]["replaced_by"] == []
    hidden = ("SEM_MARCA_214", "INTERNO_215", "ALHEIO_216", unmarked, internal, foreign)
    assert "Lexical retrieval" in caplog.text
    for marker in (*hidden, session["X-Public-Session"]):
        assert marker not in json.dumps(report) + caplog.text
    # A conta sem restrição continua a ver o documento sem marca pública.
    assert unmarked in found(search(client, manager, "matrícula balcão"))

    assert patch(client, manager, document, is_public=False).status_code == 200
    assert search(client, session, "matrícula balcão")["results"] == []


def test_marking_a_document_public_requires_a_new_publication(
    client: TestClient, monkeypatch: pytest.MonkeyPatch
) -> None:
    _, manager = _world(client)
    document, rule = source(client, manager, RULE)
    publish(client, manager, [rule])
    _serve(monkeypatch, institution_of(client, manager, document))
    session = public_session(client)
    assert patch(client, manager, document, is_public=True).status_code == 200
    assert search(client, session, "matrícula")["results"] == []
    publish(client, manager, [rule])
    assert rule in found(search(client, session, "matrícula"))


def test_invalid_sessions_share_one_refusal(
    client: TestClient, monkeypatch: pytest.MonkeyPatch, test_engine: Engine
) -> None:
    _, manager = _world(client)
    _, other = _world(client)
    document, rule = source(client, manager, RULE, public=True)
    foreign_document, _ = source(client, other, RULE, public=True)
    publish(client, manager, [rule])
    _serve(monkeypatch, institution_of(client, other, foreign_document))
    foreign = public_session(client)
    _serve(monkeypatch, institution_of(client, manager, document))
    valid, expired = public_session(client), public_session(client)
    with test_engine.begin() as conn:
        stored = conn.execute(text("SELECT token_hash FROM public_sessions")).scalars().all()
        assert expired["X-Public-Session"] not in stored and len(stored) == 3
        conn.execute(
            text(
                "UPDATE public_sessions SET created_at = now() - interval '2 hours', "
                "expires_at = now() - interval '1 second' WHERE token_hash = :hash"
            ),
            {"hash": hashlib.sha256(expired["X-Public-Session"].encode()).hexdigest()},
        )
    refused = [
        client.post(PUBLIC_SEARCH, headers=headers, json={"query": "matrícula"})
        for headers in ({}, {"X-Public-Session": "inventado"}, expired, foreign, manager)
    ]
    assert {r.status_code for r in refused} == {401}
    assert len({r.text for r in refused}) == 1
    assert rule in found(search(client, valid, "matrícula"))
    # Uma sessão pública não abre as rotas das contas.
    assert client.post(SEARCH, headers=valid, json={"query": "matrícula"}).status_code == 401
    for extra in ({"institution_id": "x"}, {"reference_date": "2026-01-01"}):
        body = {"query": "matrícula"} | extra
        assert client.post(PUBLIC_SEARCH, headers=valid, json=body).status_code == 422
    # Abrir uma sessão nova elimina as expiradas da mesma instituição.
    public_session(client)
    with test_engine.connect() as conn:
        assert conn.execute(text("SELECT count(*) FROM public_sessions")).scalar_one() == 3


def test_public_access_is_off_without_a_valid_institution(
    client: TestClient, monkeypatch: pytest.MonkeyPatch, test_engine: Engine
) -> None:
    assert Settings.model_fields["public_institution_id"].default is None
    _, manager = _world(client)
    document, rule = source(client, manager, RULE, public=True)
    publish(client, manager, [rule])
    institution = institution_of(client, manager, document)
    _serve(monkeypatch, institution)
    session = public_session(client)
    with test_engine.begin() as conn:
        conn.execute(
            text("UPDATE institutions SET is_active = false WHERE id = :id"), {"id": institution}
        )
    bodies = set()
    for value in (None, "", "DEMO", "00000000-0000-4000-8000-000000000001", institution):
        _serve(monkeypatch, value)
        for response in (
            client.post(PUBLIC_SESSIONS),
            client.post(PUBLIC_SEARCH, headers=session, json={"query": "matrícula"}),
        ):
            assert response.status_code == 503
            bodies.add(response.text)
    assert len(bodies) == 1


def test_public_and_role_restriction_are_incompatible(
    client: TestClient, test_engine: Engine
) -> None:
    _, manager = _world(client)
    body = {"title": "Fictício", "is_public": True, "access_roles": ["staff"]}
    assert client.post(DOCS, headers=manager, json=body).status_code == 422
    document, _ = source(client, manager, RULE, roles=("staff",))
    assert patch(client, manager, document, is_public=True).status_code == 422
    assert patch(client, manager, document, is_public=None).status_code == 422
    opened = patch(client, manager, document, is_public=True, access_roles=[])
    assert opened.status_code == 200 and opened.json()["is_public"] is True
    assert patch(client, manager, document, access_roles=["staff"]).status_code == 422
    with (
        pytest.raises(IntegrityError, match="ck_documents_public_without_roles"),
        test_engine.begin() as conn,
    ):
        conn.execute(text("UPDATE documents SET access_roles = ARRAY['staff']"))
