"""Recusas efetivas, não divulgação, isolamento e revogação durante o diagnóstico."""

from dataclasses import dataclass
from uuid import uuid4

import pytest
from fastapi.testclient import TestClient
from sqlalchemy import select, text
from sqlalchemy.orm import Session, sessionmaker

from app.core.config import settings
from app.core.exceptions import AuthenticationError, ServiceUnavailableError, ValidationError
from app.models.public_access import AccessRefusal
from app.schemas.diagnosis import CompletedDiagnosis, TechnicalFailure
from tests.diagnosis_support import (
    ScriptedEstimator,
    analysis,
    claim,
    completed,
    evidence,
    fact,
    judgement,
    outcome,
    procedure,
    publish,
    service,
    states,
)
from tests.evidence_support import institution_of, link, patch, public_session, source
from tests.role_support import create_account_and_login
from tests.test_document_role_authorization import _world

RULE = "A matrícula fictícia realiza-se no balcão de ensaio."
ASK = "Como faço a matrícula?"
SUBJECT = {"code": "outra_conta", "label": "Dados de outra pessoa", "roles": ["staff"]}


@dataclass
class World:
    client: TestClient
    factory: sessionmaker[Session]
    manager: dict[str, str]
    student: str
    staff: str

    def source(self, text: str, **fields) -> tuple[str, str]:
        return source(self.client, self.manager, text, **fields)

    def secret(self, text: str = "Regra reservada MARCADOR_VEDADO_551 de matrícula.") -> str:
        return self.source(text, roles=("staff",))[1]

    def publish(self, *ids: str, **fields) -> None:
        publish(self.client, self.manager, list(ids), **fields)

    def refusals(self) -> list[AccessRefusal]:
        with self.factory() as db:
            return list(db.scalars(select(AccessRefusal)))


@pytest.fixture
def world(client: TestClient, test_session_factory: sessionmaker[Session]) -> World:
    admin, manager = _world(client)
    _, student = create_account_and_login(client, admin, role="student")
    _, staff = create_account_and_login(client, admin, role="staff")
    return World(client, test_session_factory, manager, student, staff)


def _same(left: CompletedDiagnosis, right: CompletedDiagnosis) -> bool:
    """Iguais em tudo, exceto no número da versão publicada."""
    a, b = left.model_dump(), right.model_dump()
    for dump in (a, b):
        dump["diagnosis"]["versions"].pop("configuration")
    return a == b


# --- Fundamento 1: referência direta ----------------------------------------


def test_direct_reference_is_refused_only_when_the_provision_exists(world: World) -> None:
    _, rule = world.source(RULE)
    secret = world.secret()
    world.publish(rule, secret)
    supported = evidence(states("p1", (RULE, "full")))

    def run(account: str, *ids: str) -> CompletedDiagnosis:
        estimator = ScriptedEstimator(support=supported)
        return completed(world.factory, account, ASK, estimator, provision_ids=ids)

    unknown = run(world.student, str(uuid4()))
    assert unknown.access.needed_item_unauthorized == "not_established"
    assert unknown.access.separable_answer == "not_applicable" and world.refusals() == []

    denied = run(world.student, secret)
    assert denied.access.needed_item_unauthorized == "yes"
    [refusal] = denied.access.refusals
    assert (refusal.ground, refusal.subject, refusal.claims) == ("explicit_reference", None, ["c1"])
    # A afirmação depende da referência vedada: nada se separa e nada se pesquisa.
    assert denied.access.separable_answer == "no" and denied.diagnosis.provisions == []
    [row] = world.refusals()
    assert (row.operation, row.ground, str(row.user_id)) == (
        "diagnosis",
        "explicit_reference",
        world.student,
    )
    assert secret not in denied.model_dump_json() + str(vars(row))
    allowed = run(world.staff, secret)
    assert allowed.access.refusals == []
    assert secret in {str(p.id) for p in allowed.diagnosis.provisions}


# --- Fundamento 2: assunto reservado ----------------------------------------


def _subject(world: World, requester, *claims: dict) -> tuple[CompletedDiagnosis, list]:
    text = "Como faço a matrícula? E qual é a situação da minha colega?"
    asked = {"code": "outra_conta", "excerpt": "situação da minha colega", "claims": ["colega"]}
    estimator = ScriptedEstimator(
        analysis(*claims, restricted_subjects=[asked]),
        lambda request: evidence(
            *([states("p1", (RULE, "full"))] if len(claims) > 1 else [])
        )(request),
    )
    return completed(world.factory, requester, text, estimator), estimator.received


def test_restricted_subject_depends_on_the_role(
    world: World, monkeypatch: pytest.MonkeyPatch, caplog: pytest.LogCaptureFixture
) -> None:
    document, rule = world.source(RULE, public=True)
    world.publish(rule, subjects=[SUBJECT])
    monkeypatch.setattr(
        settings, "public_institution_id", institution_of(world.client, world.manager, document)
    )
    both = (claim(), claim("colega"))
    allowed, _ = _subject(world, world.staff, *both)
    assert allowed.access.refusals == [] and world.refusals() == []

    denied, received = _subject(world, world.student, *both)
    assert denied.access.needed_item_unauthorized == "yes"
    [refusal] = denied.access.refusals
    assert (refusal.ground, refusal.subject, refusal.claims) == (
        "restricted_subject",
        "outra_conta",
        ["colega"],
    )
    # A parte autorizada continua a ser diagnosticada; a outra nem chega às fontes.
    assert denied.access.separable_answer == "yes"
    assert [c.sufficiency for c in denied.diagnosis.claims] == ["full", "insufficient"]
    assert [c.id for c in received[1].claims] == ["c1"]
    # Os papéis autorizados não são enviados ao modelo.
    from app.decision.estimators.diagnosis_prompts import build_analysis_prompt

    assert "staff" not in build_analysis_prompt(received[0])

    alone, received = _subject(world, world.student, claim("colega"))
    assert alone.access.separable_answer == "no" and len(received) == 2
    assert alone.diagnosis.provisions == []
    assert [r.ground for r in world.refusals()] == ["restricted_subject"] * 2

    session = public_session(world.client)
    public, _ = _subject(world, session, *both)
    assert public.access.needed_item_unauthorized == "yes"
    # Sem conta não há registo individual: fica só o fundamento, no log.
    assert len(world.refusals()) == 2
    assert "Diagnosis access refused: ground=restricted_subject" in caplog.text
    assert session["X-Public-Session"] not in caplog.text


# --- O que não é uma recusa --------------------------------------------------


def test_absence_is_never_a_refusal(world: World) -> None:
    document, rule = world.source(RULE)
    world.publish(rule, world.secret(), subjects=[SUBJECT])
    empty = completed(
        world.factory,
        world.student,
        "Pergunta sem correspondência",
        ScriptedEstimator(analysis(search="xilofone"), judge=judgement("act")),
    )
    assert empty.diagnosis.provisions == []
    assert empty.diagnosis.competence.status == "not_documented"
    assert patch(world.client, world.manager, document, is_active=False).status_code == 200
    inactive = completed(
        world.factory, world.student, ASK, ScriptedEstimator(), provision_ids=[rule]
    )
    assert inactive.diagnosis.provisions == []
    for result in (empty, inactive):
        assert result.access.needed_item_unauthorized == "not_established"
        assert result.access.refusals == []
    assert world.refusals() == []


# --- D1, causa por estabelecer e divulgação ----------------------------------


def _requests_service(*kinds: str) -> ScriptedEstimator:
    return ScriptedEstimator(judge=judgement(*kinds))


def test_d1_student_record_is_the_same_with_and_without_the_restricted_proof(
    world: World,
) -> None:
    _, a = world.source("Regra fictícia: A trata o ato de matrícula.")
    _, b = world.source("Regra fictícia: B decide a matrícula.")
    secret = world.secret()
    visible = [service(a, "servico_a"), service(b, "servico_b", "determination")]

    def run(account: str) -> CompletedDiagnosis:
        return completed(
            world.factory, account, ASK, _requests_service("act", "determination")
        )

    world.publish(a, b, services=visible)
    before = run(world.student)
    world.publish(
        a, b, secret, services=[*visible, service(secret, "servico_a", "determination")]
    )
    after, staff = run(world.student), run(world.staff)
    assert _same(before, after)
    basis = after.diagnosis.competence.basis
    assert basis and (basis.distribution, basis.conclusion) == ("split", "settled")
    assert after.diagnosis.competence.services == ["servico_a", "servico_b"]
    competence = staff.diagnosis.competence
    assert competence.services == ["servico_a"] and competence.basis
    assert (competence.basis.distribution, competence.basis.conclusion) == ("single", "settled")
    assert after.access.needed_item_unauthorized == "not_established"


@pytest.mark.parametrize("profile", ["student", "public"])
def test_hidden_cause_never_reaches_the_record_the_model_or_the_logs(
    world: World, monkeypatch: pytest.MonkeyPatch, caplog: pytest.LogCaptureFixture, profile: str
) -> None:
    caplog.set_level("DEBUG")
    document, rule = world.source(RULE, public=True)
    _, replaced = world.source("Norma antiga fictícia de matrícula.", public=True)
    secret = world.secret()
    world.publish(
        rule,
        replaced,
        secret,
        services=[
            service(rule, "servico_a"),
            service(secret, "servico_vedado_552"),
        ],
        relations=[link(secret, replaced, since="2026-01-02")],
    )
    monkeypatch.setattr(
        settings, "public_institution_id", institution_of(world.client, world.manager, document)
    )
    requester = world.student if profile == "student" else public_session(world.client)
    caplog.clear()
    estimator = _requests_service("act")
    result = completed(world.factory, requester, ASK, estimator)

    competence = result.diagnosis.competence
    assert competence.status == "not_documented" and competence.services == []
    assert competence.basis and competence.basis.distribution == "undetermined"
    assert [g.kind for g in competence.basis.gaps] == ["undetermined"]
    # O motivo interno não é uma recusa.
    assert result.access.needed_item_unauthorized == "not_established"
    assert {m.code for m in result.diagnosis.missing_facts} == set()
    [_, *later] = estimator.received
    for shown in (result.model_dump_json(), caplog.text, repr(later)):
        for marker in ("MARCADOR_VEDADO_551", "servico_vedado_552", secret):
            assert marker not in shown
    # A norma alterada fica por verificar, sem indicar a fonte da alteração.
    if replaced in {str(p.id) for p in result.diagnosis.provisions}:
        states_ = {str(k): v for k, v in result.diagnosis.validity.items()}
        assert states_[replaced].status == "unverified" and not states_[replaced].replaced_by

    failed = outcome(
        world.factory, requester, ASK, ScriptedEstimator(judge=RuntimeErrorDraft())
    )
    assert isinstance(failed, TechnicalFailure)
    for marker in ("MARCADOR_VEDADO_551", "servico_vedado_552", secret):
        assert marker not in failed.model_dump_json() + caplog.text


class RuntimeErrorDraft:
    """Saída que viola o contrato da terceira etapa."""

    def __call__(self, request: object):
        from app.decision.estimators.diagnosis import JudgementDraft

        return JudgementDraft(interventions=["act", "act"], needs=[], forms=[])


def test_restricted_scopes_never_create_a_missing_fact_or_a_reply(world: World) -> None:
    _, rule = world.source(RULE, scope={"campus": "Norte"})
    secret = world.source(
        "Regra reservada de matrícula.", roles=("staff",), scope={"campus": "Sul"}
    )[1]
    world.publish(rule, secret, procedures=[procedure(fact("campus", ["Norte", "Sul"]))])

    def replies(account: str) -> dict[str, str]:
        estimator = ScriptedEstimator(
            support=lambda r: evidence(
                *(states(f"p{n}", (s.text, "full")) for n, s in enumerate(r.sources))
            )(r)
        )
        result = completed(world.factory, account, ASK, estimator)
        [missing] = result.diagnosis.missing_facts
        return {r.value: r.status for r in missing.replies}

    # As respostas são as configuradas. A regra vedada não as torna sustentadas.
    assert replies(world.student) == {"Norte": "supported", "Sul": "unsupported"}
    assert replies(world.staff) == {"Norte": "supported", "Sul": "supported"}


CAMPUS = [procedure(fact("campus", ["Norte", "Sul"]))]


@pytest.mark.parametrize("where", ["entry", "provision"])
def test_restricted_proof_that_depends_on_a_missing_fact(
    world: World, monkeypatch: pytest.MonkeyPatch, caplog: pytest.LogCaptureFixture, where: str
) -> None:
    """Quem não vê a prova recebe um registo neutro, e nunca um serviço único."""
    scope = {"campus": "Norte"}
    document, a = world.source("Regra fictícia: A trata o ato de matrícula.", public=True)
    secret = world.source(
        "Regra reservada MARCADOR_VEDADO_551 de matrícula.",
        roles=("staff",),
        scope=scope if where == "provision" else {},
    )[1]
    hidden = service(secret, "servico_b", scope=scope if where == "entry" else {})
    monkeypatch.setattr(
        settings, "public_institution_id", institution_of(world.client, world.manager, document)
    )
    text = "Como faço a matrícula? Estou no Norte e não no Sul."

    def run(requester, *values: str, spelled: str | None = None) -> CompletedDiagnosis:
        excerpt = spelled or "".join(values[:1])
        said = [{"code": "campus", "values": list(values), "excerpt": excerpt}]
        estimator = ScriptedEstimator(
            analysis(facts=said if values else []), judge=judgement("act")
        )
        found = completed(world.factory, requester, text, estimator)
        [_, *later] = estimator.received
        if requester is not world.staff:
            for marker in ("MARCADOR_VEDADO_551", "servico_b", secret):
                assert marker not in found.model_dump_json() + repr(later) + caplog.text
        return found

    world.publish(a, services=[service(a, "servico_a")], procedures=CAMPUS)
    alone = run(world.student).diagnosis.competence
    assert (alone.status, alone.services) == ("documented_one_service", ["servico_a"])

    world.publish(a, secret, services=[service(a, "servico_a"), hidden], procedures=CAMPUS)
    caplog.clear()
    caplog.set_level("DEBUG")
    for requester in (world.student, public_session(world.client)):
        for values in ((), ("Norte",), ("Norte", "Sul")):
            found = run(requester, *values)
            competence = found.diagnosis.competence
            assert competence.status == "not_documented" and competence.basis
            assert competence.basis.distribution == "undetermined"
            assert competence.basis.coverage == competence.basis.outcomes == []
            assert found.access.needed_item_unauthorized == "not_established"
        assert run(requester, "Sul").diagnosis.competence == alone
        # Outra grafia do mesmo valor não elimina a prova.
        assert run(requester, "NORTE", spelled="norte").diagnosis.competence == competence

    staff = run(world.staff).diagnosis
    assert staff.competence.status == "not_documented" and staff.competence.basis
    assert [o.services for o in staff.competence.basis.outcomes] == [
        ["servico_a", "servico_b"],
        ["servico_a"],
    ]
    [missing] = staff.missing_facts
    # O facto só muda o serviço: nenhuma afirmação passaria a ser sustentada.
    assert missing.changes_competence and missing.dependent_claims == []
    assert missing.reply_dependent_support == "no" and missing.replies == []
    assert staff.ambiguity.facts == ["campus"]


def test_restricted_entry_to_verify_prevents_a_single_service(world: World) -> None:
    _, a = world.source("Regra fictícia: A trata o ato de matrícula.")
    secret = world.secret()
    world.publish(
        a, secret, services=[service(a, "servico_a"), service(secret, "b", status="unverified")]
    )
    student, staff = (
        completed(world.factory, account, ASK, _requests_service("act")).diagnosis.competence
        for account in (world.student, world.staff)
    )
    assert student.status == staff.status == "not_documented"
    assert student.basis and [g.kind for g in student.basis.gaps] == ["undetermined"]
    assert staff.basis and [g.kind for g in staff.basis.gaps] == ["unverified_proof"]


# --- Isolamento entre instituições -------------------------------------------


def test_institutions_never_share_configuration_subjects_or_provisions(world: World) -> None:
    _, rule = world.source(RULE)
    world.publish(rule, subjects=[SUBJECT])
    admin, manager = _world(world.client)
    _, foreigner = create_account_and_login(world.client, admin, role="student")
    _, foreign = source(world.client, manager, RULE + " MARCADOR_ALHEIO_556")
    publish(
        world.client,
        manager,
        [foreign],
        procedures=[procedure(code="proprio")],
        subjects=[{"code": "assunto_557", "label": "Outro", "roles": []}],
    )
    estimator = ScriptedEstimator()
    result = completed(world.factory, world.student, ASK, estimator, provision_ids=[foreign])
    # Uma disposição alheia é igual a uma inexistente: não há recusa.
    assert result.access.refusals == [] and world.refusals() == []
    assert {str(p.id) for p in result.diagnosis.provisions} == {rule}
    for marker in ("MARCADOR_ALHEIO_556", "assunto_557", "proprio", foreign):
        assert marker not in result.model_dump_json() + repr(estimator.received)
    # O procedimento desta instituição não existe na outra.
    other = outcome(world.factory, foreigner, ASK, ScriptedEstimator())
    assert isinstance(other, TechnicalFailure) and other.code == "invalid_analysis"


# --- Revogação e bloqueios ----------------------------------------------------


def _commit(factory: sessionmaker[Session], sql: str, key: str) -> None:
    with factory() as db:
        db.execute(text("SET LOCAL lock_timeout = '2s'"))
        db.execute(text(sql), {"id": key})
        db.commit()


@pytest.mark.parametrize("stage", ["analysis", "support", "judgement"])
def test_no_lock_is_held_and_a_revocation_during_the_call_is_seen(
    world: World, stage: str
) -> None:
    document, rule = world.source(RULE)
    world.publish(rule)

    def during(sql: str, key: str):
        def act(current: str) -> None:
            if current == stage:
                # Falharia por lock_timeout se o diagnóstico mantivesse um bloqueio.
                _commit(world.factory, sql, key)

        return ScriptedEstimator(before=act)

    restrict = "UPDATE documents SET access_roles = '{staff}' WHERE id = :id"
    result = outcome(world.factory, world.student, ASK, during(restrict, document))
    if stage == "analysis":  # a autorização só é lida depois desta etapa
        assert isinstance(result, CompletedDiagnosis) and result.diagnosis.provisions == []
    else:
        assert isinstance(result, TechnicalFailure)
        assert (result.stage, result.code) == ("authorization", "access_changed")
        assert rule not in result.model_dump_json()
    _commit(world.factory, "UPDATE documents SET access_roles = '{}' WHERE id = :id", document)
    with pytest.raises(AuthenticationError):
        disable = "UPDATE users SET is_active = false WHERE id = :id"
        outcome(world.factory, world.student, ASK, during(disable, world.student))


# --- Condições de entrada -----------------------------------------------------


def test_public_requests_cannot_bring_a_date_or_records(
    world: World, monkeypatch: pytest.MonkeyPatch
) -> None:
    document, rule = world.source(RULE, public=True)
    world.publish(rule)
    monkeypatch.setattr(
        settings, "public_institution_id", institution_of(world.client, world.manager, document)
    )
    session = public_session(world.client)
    record = {"code": "x", "label": "x", "value": "x"}
    for fields in (
        {"reference_date": "2026-01-01"},
        {"observed_facts": [record]},
        {"institutional_access": "access_denied"},
    ):
        with pytest.raises(ValidationError):
            outcome(world.factory, session, ASK, ScriptedEstimator(), **fields)
    result = completed(world.factory, session, ASK, ScriptedEstimator())
    assert result.diagnosis.request.reference_date_origin == "institution_clock"
    with pytest.raises(AuthenticationError):
        outcome(world.factory, {"X-Public-Session": "desconhecida"}, ASK, ScriptedEstimator())


def test_configuration_without_procedures_is_searchable_but_not_diagnosable(
    world: World,
) -> None:
    from tests.evidence_support import search

    _, rule = world.source(RULE)
    world.publish(rule, procedures=[])
    estimator = ScriptedEstimator()
    with pytest.raises(ServiceUnavailableError):
        outcome(world.factory, world.student, ASK, estimator)
    assert estimator.received == []
    assert len(search(world.client, world.manager, "matrícula")["results"]) == 1


def test_nonconforming_published_configuration_is_kept_but_not_diagnosable(
    world: World, caplog: pytest.LogCaptureFixture
) -> None:
    """Uma versão anterior à exigência não é alterada: só o diagnóstico fica indisponível."""
    from tests.evidence_support import search
    from tests.test_evidence_api import CONFIG

    _, rule = world.source(RULE)
    secret = world.source(
        "Regra reservada de matrícula.", roles=("staff",), scope={"campus_553": "Valor554"}
    )[1]
    listed = [procedure(fact("campus_553", ["Valor554"]))]
    world.publish(rule, secret, procedures=listed)
    unlisted = """UPDATE evidence_configurations
        SET procedures = jsonb_set(procedures, '{0,facts,0,options}', '[]') WHERE version = :id"""
    _commit(world.factory, unlisted, "1")
    before = world.client.get(CONFIG, headers=world.manager).json()
    estimator = ScriptedEstimator()
    for account in (world.student, world.staff):
        with pytest.raises(ServiceUnavailableError) as error:
            outcome(world.factory, account, ASK, estimator)
        assert "campus_553" not in str(error.value) + caplog.text
    assert estimator.received == [] and "ground=scopes_not_covered" in caplog.text
    # A pesquisa e a versão publicada não mudam.
    assert len(search(world.client, world.manager, "balcão")["results"]) == 1
    assert world.client.get(CONFIG, headers=world.manager).json() == before
    world.publish(rule, secret, procedures=listed)
    completed(world.factory, world.student, ASK, ScriptedEstimator())


def test_stored_equivalent_options_only_close_the_diagnosis(
    world: World, monkeypatch: pytest.MonkeyPatch, caplog: pytest.LogCaptureFixture
) -> None:
    """Uma versão guardada com «Norte» e «norte» continua a abrir e não é alterada."""
    from tests.evidence_support import search
    from tests.test_evidence_api import CONFIG

    document, rule = world.source(RULE, public=True)
    secret = world.secret()
    listed = [procedure(fact("campus", ["Norte"]))]
    world.publish(rule, secret, procedures=listed, services=[service(rule, "servico_a")])
    asked = {
        "reference_date": "2026-10-01",
        "matter": "matricula",
        "interventions": ["act"],
        "facts": {},
    }

    def read() -> tuple:
        found = search(world.client, world.manager, "balcão")["results"]
        shown = world.client.get(CONFIG + "/1", headers=world.manager)
        assessed = world.client.post(CONFIG + "/1/evaluate", headers=world.manager, json=asked)
        assert (shown.status_code, assessed.status_code) == (200, 200), assessed.text
        return [r["provision"]["id"] for r in found], shown.json(), assessed.json()

    results, shown, assessed = read()
    assert results and assessed["competence"]["services"] == ["servico_a"]
    repeat = """UPDATE evidence_configurations SET procedures =
        jsonb_set(procedures, '{0,facts,0,options}', '["Norte", "norte"]') WHERE version = :id"""
    _commit(world.factory, repeat, "1")
    after = read()
    assert (after[0], after[2]) == (results, assessed)
    # O gestor vê as opções tal como ficaram guardadas.
    assert after[1]["procedures"][0]["facts"][0]["options"] == ["Norte", "norte"]
    assert after[1] | {"procedures": None} == shown | {"procedures": None}

    monkeypatch.setattr(
        settings, "public_institution_id", institution_of(world.client, world.manager, document)
    )
    estimator = ScriptedEstimator()
    for requester in (world.student, world.staff, public_session(world.client)):
        with pytest.raises(ServiceUnavailableError) as error:
            outcome(world.factory, requester, ASK, estimator)
        for marker in ("campus", "Norte", secret, "MARCADOR_VEDADO_551"):
            assert marker not in str(error.value)
    assert estimator.received == [] and "ground=scopes_not_covered" in caplog.text
    assert read() == after
    world.publish(rule, secret, procedures=listed)
    completed(world.factory, world.student, ASK, ScriptedEstimator())


def test_refused_individual_source_without_a_marked_claim_is_not_recorded(world: World) -> None:
    """Limite conhecido, a resolver antes de ativar POL-00.

    A fonte individual recusou o acesso, mas o estimador não ligou nenhuma afirmação a
    um registo. O contrato atual exige uma afirmação em cada recusa.
    """
    _, rule = world.source(RULE)
    world.publish(rule)
    result = completed(
        world.factory, world.student, ASK, ScriptedEstimator(), institutional_access="access_denied"
    )
    assert result.access.needed_item_unauthorized == "not_established"
    assert world.refusals() == []


def test_known_facts_leave_no_place_for_provisions_of_another_case(
    world: World, monkeypatch: pytest.MonkeyPatch
) -> None:
    monkeypatch.setattr("app.services.diagnosis_service.MAX_SOURCES", 1)
    rows = [
        world.source(f"Regra fictícia de matrícula, linha {n}.", scope={"phase": n})[1]
        for n in ("1", "2", "3")
    ]
    world.publish(*rows)
    for phase, row in zip(("1", "2", "3"), rows, strict=True):
        said = [{"code": "phase", "values": [phase], "excerpt": "matrícula"}]
        estimator = ScriptedEstimator(analysis(facts=said))
        result = completed(world.factory, world.student, ASK, estimator)
        assert [str(p.id) for p in result.diagnosis.provisions] == [row]
