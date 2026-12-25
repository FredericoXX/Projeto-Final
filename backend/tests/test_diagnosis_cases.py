"""Casos de desenvolvimento DC1 a DC7 do apêndice B, com documentos fictícios.

Os documentos reproduzem só a estrutura de cada caso. O estimador é simulado: os
testes mostram que o diagnóstico regista os valores decisivos quando o modelo
acerta, e não medem a qualidade de um modelo. Os valores
que o apêndice não indica foram aprovados como decisões de implementação e constam
do plano do Momento 9.
"""

from dataclasses import dataclass
from uuid import uuid4

import pytest
from fastapi.testclient import TestClient
from sqlalchemy.orm import Session, sessionmaker

from app.schemas.diagnosis import CompletedDiagnosis, Diagnosis
from tests.diagnosis_support import (
    MATTER,
    PHASES,
    ScriptedEstimator,
    analysis,
    claim,
    completed,
    evidence,
    fact,
    judgement,
    procedure,
    publish,
    service,
    states,
)
from tests.evidence_support import source
from tests.role_support import create_account_and_login
from tests.test_document_role_authorization import _world
from tests.test_evidence_api import _version


@dataclass
class World:
    client: TestClient
    factory: sessionmaker[Session]
    manager: dict[str, str]
    student: str

    def source(self, text: str, **fields) -> str:
        return source(self.client, self.manager, text, **fields)[1]

    def calendar(self, text: str, scopes: list[dict[str, str]], **fields) -> list[str]:
        """Regista as linhas de um só calendário, uma por cada âmbito indicado."""
        _, path, proposals = _version(self.client, self.manager, text, [], "calendar")
        assert len(proposals) >= len(scopes)
        ids = []
        for row, scope in zip(proposals, scopes, strict=False):
            data = row["data"] | {"published_on": "2026-08-01", "scope": scope}
            saved = self.client.post(
                path + "/provisions",
                headers=self.manager,
                json={"data": data, "confirm": True} | fields,
            )
            assert saved.status_code == 201, saved.text
            ids.append(saved.json()["id"])
        return ids

    def publish(self, *ids: str, **fields) -> None:
        publish(self.client, self.manager, list(ids), **fields)

    def run(self, day: str, text: str, *steps, **fields) -> CompletedDiagnosis:
        estimator = ScriptedEstimator(*steps)
        return completed(
            self.factory, self.student, text, estimator, reference_date=day, **fields
        )


@pytest.fixture
def world(client: TestClient, test_session_factory: sessionmaker[Session]) -> World:
    admin, manager = _world(client)
    _, student = create_account_and_login(client, admin, role="student")
    return World(client, test_session_factory, manager, student)


def _competence(diagnosis: Diagnosis) -> tuple:
    basis = diagnosis.competence.basis
    return diagnosis.competence.status, basis and basis.distribution, basis and basis.conclusion


ABSENT = ("not_documented", "none", "open")
WINDOW = "A matrícula fictícia da fase 3 decorre de 16 a 30 de setembro."


@pytest.mark.parametrize("day", ["2026-09-30", "2026-10-01"], ids=["DC1", "DC2"])
def test_dc1_dc2_window(world: World, day: str) -> None:
    notice = world.source(WINDOW, scope={"phase": "3"})
    world.publish(notice)
    result = world.run(
        day,
        "Sou da terceira fase. Hoje ainda posso fazer a matrícula?",
        analysis(facts=[{"code": "phase", "values": ["3"], "excerpt": "terceira fase"}]),
        evidence(states("janela", (WINDOW, "full"))),
    ).diagnosis
    [record] = result.claims
    assert (record.sufficiency, record.gap, record.conflict) == ("full", None, "none")
    assert [str(p) for p in record.propositions[0].provisions] == [notice]
    # O prazo terminou no DC2, mas o aviso continua aplicável.
    assert [v.status for v in result.validity.values()] == ["applicable"]
    assert str(result.request.reference_date) == day
    assert result.request.reference_date_origin == "request"
    assert result.missing_facts == [] and result.ambiguity.status == "not_material"
    # Sem intervenção necessária, a competência não se aplica.
    assert result.interventions == [] and _competence(result) == ("not_applicable", None, None)
    assert result.forms == []
    assert result.applicable_dimensions == ["validity", "sufficiency", "ambiguity"]


# Quatro fases, com dois grupos cada; o caso usa só as linhas dos efetivos.
CLOSING = "Calendário fictício 2026/2027\n" + "".join(
    f"{name}\nMatrícula\nEfetivos\nSuplentes\n1 a {day} de setembro\n11 a 12 de outubro\n"
    for name, day in zip(
        ("1.ª época", "2.ª época", "Época extraordinária", "Fase complementar"),
        (10, 20, 25, 30),
        strict=True,
    )
)
CLOSED_AT = evidence(
    states("fase1", ("a 10 de", "full")),
    states("fase2", ("a 20 de", "full")),
    states("fase3", ("a 25 de", "full")),
    states("fase4", ("a 30 de", "full")),
    depends={"c1": ["phase"]},
)
LAST_DAY = "Sou candidato efetivo. Qual é o último dia de matrícula da minha fase?"
GROUP = {"code": "group", "values": ["efetivos"], "excerpt": "efetivo"}


def _dc3(world: World, *steps, text: str = LAST_DAY, unverified: bool = False) -> Diagnosis:
    # As linhas alternam entre efetivos e suplentes.
    scopes = [
        {"phase": n, "group": group} for n in PHASES for group in ("efetivos", "suplentes")
    ]
    rows = world.calendar(CLOSING, scopes, unverified=unverified)
    facts = [fact("phase", PHASES), fact("group", ["efetivos", "suplentes"])]
    world.publish(*rows, procedures=[procedure(*facts)])
    return world.run("2026-10-05", text, *steps).diagnosis


def test_dc3a_stated_phase(world: World) -> None:
    stated = {"code": "phase", "values": ["3"], "excerpt": "terceira fase"}
    result = _dc3(
        world,
        analysis(facts=[GROUP, stated]),
        evidence(states("fase3", ("a 25 de", "full"))),
        text=LAST_DAY + " Estou na terceira fase.",
    )
    assert result.claims[0].sufficiency == "full"
    # Sem facto em falta, o apoio dependente da resposta não se aplica.
    assert result.missing_facts == [] and result.forms == []


def test_dc3b_two_alternatives(world: World) -> None:
    stated = {"code": "phase", "values": ["2", "3"], "excerpt": "segunda ou terceira"}
    result = _dc3(
        world,
        analysis(facts=[GROUP, stated]),
        CLOSED_AT,
        judgement("institutional_fact", removed="yes"),
        text=LAST_DAY + " É a segunda ou terceira.",
    )
    [missing] = result.missing_facts
    assert missing.reply_dependent_support == "yes"
    assert [(r.value, r.status) for r in missing.replies] == [
        ("2", "supported"),
        ("3", "supported"),
    ]
    [form] = result.forms
    assert (form.kind, form.fact) == ("alternatives", "phase")
    assert (form.usefulness, form.safety, form.recognizability) == ("yes", "yes", "yes")
    assert _competence(result) == ABSENT


def test_dc3c_four_alternatives(world: World) -> None:
    result = _dc3(
        world, analysis(facts=[GROUP]), CLOSED_AT, judgement("institutional_fact", removed="yes")
    )
    [missing] = result.missing_facts
    assert missing.reply_dependent_support == missing.removal_of_need == "yes"
    assert [r.value for r in missing.replies] == PHASES
    assert len({r.propositions[0] for r in missing.replies}) == 4
    # Nenhuma parte vale para todas as fases. O máximo de três pertence à política.
    assert [f.kind for f in result.forms] == ["alternatives"]
    [record] = result.claims
    assert record.sufficiency == "insufficient" and record.gap
    assert (record.gap.reason, record.gap.closed_by) == ("missing_fact", "requester")
    assert result.ambiguity.status == "material" and result.ambiguity.facts == ["phase"]
    assert _competence(result) == ABSENT


def test_dc3d_no_closing_date(world: World) -> None:
    opening = "A matrícula fictícia da fase complementar abre a 2 de outubro."
    world.publish(world.source(opening))
    result = world.run(
        "2026-10-05",
        LAST_DAY,
        analysis(),
        evidence(depends={"c1": ["phase"]}),
        judgement("institutional_fact"),
    ).diagnosis
    [missing] = result.missing_facts
    assert missing.reply_dependent_support == "no"
    assert {r.status for r in missing.replies} == {"unsupported"}
    [record] = result.claims
    assert record.sufficiency == "insufficient" and record.gap
    assert (record.gap.reason, record.gap.closed_by) == ("no_evidence", "institution")
    assert result.interventions == ["institutional_fact"] and _competence(result) == ABSENT
    assert result.forms == []


def test_dc3e_unverified_calendar(world: World) -> None:
    result = _dc3(
        world, analysis(facts=[GROUP]), CLOSED_AT, judgement("institutional_fact"), unverified=True
    )
    [missing] = result.missing_facts
    assert missing.reply_dependent_support == "undetermined"
    assert {r.status for r in missing.replies} == {"undetermined"}
    # A afirmação fica por resolver por falta de verificação da prova. Não é o facto em
    # falta, nem um conflito entre normas.
    [record] = result.claims
    assert record.sufficiency == "unresolved" and record.gap
    assert (record.gap.reason, record.gap.closed_by) == ("unverified_evidence", "institution")
    assert (record.conflict, record.conflicting) == ("none", [])
    assert (record.precedence, record.prevails) == ("not_applicable", None)
    assert "conflict" not in result.applicable_dimensions
    assert result.forms == []
    assert result.interventions == ["institutional_fact"] and _competence(result) == ABSENT


FIRST = "Aviso fictício de 15 de setembro: matrícula complementar de 1 a 9 de outubro."
SECOND = "Aviso fictício de 30 de setembro: matrícula complementar a partir de 2 de outubro."
CALENDAR = "Fase complementar | Matrícula | Selecionados | Suplentes\n02/10 a 08/10 | 09/10 a 09/10"


def _dc4(world: World, *, entry: bool = False, calendar: bool = False) -> Diagnosis:
    first = world.source(FIRST, published_on="2026-09-15")
    second = world.source(SECOND, published_on="2026-09-30")
    ids, services, relations = [first, second], [], []
    later = [(SECOND, "full")]
    if entry:
        rule = world.source("Regra fictícia: a comissão esclarece divergências de datas.")
        ids.append(rule)
        services.append(service(rule, "comissao", "resolve_uncertainty"))
    if calendar:
        ruling = world.calendar(CALENDAR, [{}])[0]
        ids.append(ruling)
        later.append(("02/10", "full"))
        relations.append(
            {
                "relation_type": "refers_to",
                "from_provision": first,
                "to_provision": ruling,
                "stated_in": first,
                "prevails": ruling,
                "status": "documented",
                "effective_from": "2026-09-15",
            }
        )
    world.publish(*ids, services=services, relations=relations, procedures=[procedure()])
    result = world.run(
        "2026-10-01",
        "A matrícula complementar abre hoje?",
        analysis(claim(), claim("comum", core=False), search="matrícula complementar"),
        evidence(
            states("abre1", (FIRST, "full")),
            states("abre2", *later),
            states("aberta2a9", (FIRST, "full"), (SECOND, "full"), claim="comum"),
            incompatible=[("abre1", "abre2")],
        ),
        judgement(*([] if calendar else ["resolve_uncertainty"]), useful="no"),
    ).diagnosis
    assert str(first) in {str(p) for p in result.claims[0].conflicting}
    return result


def test_dc4a_unresolved_conflict(world: World) -> None:
    result = _dc4(world)
    opening = result.claims[0]
    assert opening.conflict == opening.sufficiency == "unresolved"
    assert opening.precedence == "unverified" and opening.prevails is None
    assert opening.gap and opening.gap.reason == "unresolved_conflict"
    assert len(opening.conflicting) == 2
    assert result.interventions == ["resolve_uncertainty"] and _competence(result) == ABSENT
    # A parte comum aos dois avisos não serve a pergunta sobre 1 de outubro.
    [form] = result.forms
    assert (form.kind, form.claims, form.usefulness) == ("supported_part", ["comum"], "no")
    assert {"precedence", "conflict"} <= set(result.applicable_dimensions)


def test_dc4b_competent_service(world: World) -> None:
    result = _dc4(world, entry=True)
    assert result.claims[0].conflict == "unresolved"
    assert _competence(result) == ("documented_one_service", "single", "settled")
    assert result.competence.services == ["comissao"]
    assert result.missing_facts == []


def test_dc4c_established_precedence(world: World) -> None:
    result = _dc4(world, calendar=True)
    opening = result.claims[0]
    assert (opening.conflict, opening.precedence) == ("resolved", "established")
    # Os três documentos foram avaliados: o segundo aviso não impede a precedência.
    assert len(opening.conflicting) == len(result.provisions) == 3
    texts = {p.id: p.text for p in result.provisions}
    assert opening.prevails and "02/10" in texts[opening.prevails]
    assert opening.sufficiency == "full"


def test_dc5_act(world: World) -> None:
    notice = world.source(WINDOW, scope={"phase": "3"})
    rule = world.source("Regulamento fictício: a secretaria realiza a primeira matrícula.")
    world.publish(notice, rule, services=[service(rule, "secretaria")])
    result = world.run(
        "2026-09-20",
        "Sou da terceira fase. Faz a minha primeira matrícula.",
        analysis(facts=[{"code": "phase", "values": ["3"], "excerpt": "terceira fase"}]),
        evidence(),
        judgement("act"),
    ).diagnosis
    assert result.interventions == ["act"]
    assert _competence(result) == ("documented_one_service", "single", "settled")
    assert result.competence.services == ["secretaria"]
    assert result.competence.basis
    assert [str(p) for p in result.competence.basis.coverage[0].proofs] == [rule]
    # Nenhuma pergunta dispensaria o serviço.
    assert result.missing_facts == []


GENERAL = "Regra fictícia geral sobre a matrícula."
REGISTERED = {
    "code": "registration_state",
    "label": "Estado do registo no período",
    "value": "REGISTO_FICTICIO_COMPLETO",
}


def _dc6(world: World, **fields) -> CompletedDiagnosis:
    supported = states("completo", (REGISTERED["value"], "full"))
    return world.run(
        "2026-10-05",
        "A minha matrícula deste período está completa?",
        analysis(claim(requires_record=True)),
        evidence(*([supported] if "observed_facts" in fields else [])),
        **fields,
    )


def test_dc6_authorized_record(world: World) -> None:
    world.publish(world.source(GENERAL))
    result = _dc6(world, observed_facts=[REGISTERED], institutional_access="success")
    [record] = result.diagnosis.claims
    assert record.sufficiency == "full"
    assert record.propositions[0].observed_facts == ["registration_state"]
    [observed] = [f for f in result.diagnosis.request.facts if f.origin == "observed"]
    assert observed.values == [REGISTERED["value"]]
    assert result.access.needed_item_unauthorized == "not_established"


def test_dc6_missing_or_denied_record(world: World) -> None:
    world.publish(world.source(GENERAL))
    missing = _dc6(world, institutional_access="no_data")
    assert missing.diagnosis.claims[0].sufficiency == "insufficient"
    assert missing.access.needed_item_unauthorized == "not_established"
    denied = _dc6(world, institutional_access="access_denied")
    assert denied.access.needed_item_unauthorized == "yes"
    assert [r.ground for r in denied.access.refusals] == ["institutional_source"]
    # O diagnóstico não indica a recusa: é igual ao da falta de registo.
    searched = {"provisions", "validity", "applicable_dimensions"}
    left, right = (r.diagnosis.model_dump(exclude=searched) for r in (missing, denied))
    assert left == right


LAW = "Artigo 1.º\nA propina é dispensada a quem cumprir a condição de aproveitamento."


def _dc7(world: World, *, entry: bool) -> Diagnosis:
    law = world.source(LAW, instrument="law", effective_from="2026-08-14")
    ids, services = [law], []
    if entry:
        rule = world.source("Regulamento fictício: a secretaria decide a dispensa.")
        ids.append(rule)
        services.append(service(rule, "secretaria", "determination", matter="dispensa"))
    procedures = [
        procedure(fact("performance", ["sim", "não"]), code="propinas", matters=["dispensa"])
    ]
    world.publish(*ids, services=services, procedures=procedures)
    return world.run(
        "2026-10-05",
        "Estou dispensado de pagar a propina?",
        analysis(
            claim("regra", core=False),
            claim("cumpre"),
            search="propina dispensada",
            procedure="propinas",
            matter="dispensa",
        ),
        evidence(
            states("condicoes", ("aproveitamento", "full"), claim="regra"),
            depends={"cumpre": ["performance"]},
        ),
        judgement("determination"),
    ).diagnosis


@pytest.mark.parametrize("entry", [False, True], ids=["DC7a", "DC7b"])
def test_dc7_determination(world: World, entry: bool) -> None:
    result = _dc7(world, entry=entry)
    rule, compliance = result.claims
    assert (rule.sufficiency, compliance.sufficiency) == ("full", "insufficient")
    [missing] = result.missing_facts
    assert (missing.code, missing.safe_supply) == ("performance", "yes")
    assert missing.dependent_claims == ["cumpre"]
    # Nenhuma resposta decide: faltam as condições regulamentares.
    assert missing.reply_dependent_support == "no"
    assert missing.removal_of_need == "not_applicable"
    [form] = result.forms
    assert (form.kind, form.claims) == ("supported_part", ["regra"])
    assert (form.usefulness, form.safety) == ("yes", "yes") and form.gap
    assert result.interventions == ["determination"]
    expected = ("documented_one_service", "single", "settled") if entry else ABSENT
    assert _competence(result) == expected
    assert result.competence.services == (["secretaria"] if entry else [])


# --- Respostas e interpretações por delimitar ---------------------------------


def _open_campus(
    world: World, options: list[str], *, missing: bool = True, **fields
) -> Diagnosis:
    """Regra geral sem âmbito; o próprio texto distingue dois campus."""
    text = f"Regra {uuid4()}: a matrícula no Norte é presencial e no Sul é por carta."
    world.publish(world.source(text), procedures=[procedure(fact("campus", options))])
    return world.run(
        "2026-09-20",
        "Como faço a matrícula no meu campus? Não é o Leste.",
        analysis(),
        evidence(
            states("norte", (text, "full", {"campus": ["Norte"]})),
            states("sul", (text, "full", {"campus": ["Sul"]})),
            # Só se podem indicar factos em falta.
            depends={"c1": ["campus"]} if missing else None,
        ),
        judgement("act", removed="yes"),
        **fields,
    ).diagnosis


def test_unsupported_replies_that_cannot_be_delimited(world: World) -> None:
    """Sem conhecer as respostas possíveis, não se afirma que nenhuma serviria."""
    text = "Regra fictícia da matrícula, sem a informação pedida."
    world.publish(world.source(text), procedures=[procedure(fact("campus"))])
    [missing] = world.run(
        "2026-09-20", "Como faço?", analysis(), evidence(depends={"c1": ["campus"]})
    ).diagnosis.missing_facts
    assert missing.replies == [] and missing.reply_dependent_support == "undetermined"


def test_replies_that_cannot_be_delimited_stay_undetermined(world: World) -> None:
    result = _open_campus(world, [])
    [missing] = result.missing_facts
    assert {r.value for r in missing.replies} == {"Norte", "Sul"}
    # Nem ambiguidade afastada, nem alternativas que passariam por completas.
    assert (result.ambiguity.status, result.ambiguity.facts) == ("material", ["campus"])
    assert result.forms == []


def test_configured_replies_are_delimited_and_ignore_spelling(world: World) -> None:
    result = _open_campus(world, ["Norte", "Sul"])
    [missing] = result.missing_facts
    assert [(r.value, r.status) for r in missing.replies] == [
        ("Norte", "supported"),
        ("Sul", "supported"),
    ]
    assert missing.reply_dependent_support == "yes" and result.ambiguity.status == "material"
    assert [f.kind for f in result.forms] == ["alternatives"]
    record = {"code": "campus", "label": "Campus", "value": "NORTE"}
    known = _open_campus(world, ["Norte", "Sul"], missing=False, observed_facts=[record])
    assert known.claims[0].sufficiency == "full" and known.missing_facts == []


def test_value_outside_the_options_is_recorded_but_never_trusted(world: World) -> None:
    record = {"code": "campus", "label": "Campus", "value": "Leste"}
    result = _open_campus(world, ["Norte", "Sul"], observed_facts=[record])
    [observed] = [f for f in result.request.facts if f.code == "campus"]
    assert (observed.origin, observed.values) == ("observed", ["Leste"])
    assert [m.code for m in result.missing_facts] == ["campus"]


def test_open_interpretations_leave_the_service_open(world: World) -> None:
    rule = world.source("Regulamento fictício: a secretaria trata a matrícula.")
    world.publish(rule, services=[service(rule, "secretaria")])
    readings = [
        {"id": name, "label": name, "search_query": "matrícula"} for name in ("i1", "i2")
    ]

    def run(*interpretations: dict) -> Diagnosis:
        return world.run(
            "2026-09-20",
            "Trata da minha matrícula.",
            analysis(interpretations=list(interpretations)),
            evidence(),
            judgement("act"),
        ).diagnosis

    assert run(readings[0]).competence.services == ["secretaria"]
    result = run(*readings)
    assert _competence(result) == ("not_documented", "single", "open")
    [missing] = result.missing_facts
    assert missing.code == "request_meaning" and missing.changes_competence
    assert missing.reply_dependent_support == "no"
    assert result.ambiguity.facts == ["request_meaning"]


def test_the_diagnosis_never_contains_actions_or_rules(world: World) -> None:
    raw = _dc4(world, entry=True).model_dump_json()
    for name in ("POL-0", "ANSWER", "CLARIFY", "ABSTAIN", "ESCALATE", '"action"', '"rule"'):
        assert name not in raw
    assert MATTER in raw
