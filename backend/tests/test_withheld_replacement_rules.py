"""Efeito, nas regras, do que o requerente não pode ver."""

from datetime import date, timedelta
from uuid import uuid4

import pytest

from app.schemas.evidence import Relation, Status
from app.services.evidence_rules import assess
from tests.test_evidence_rules import DAY, _config, _item, _proof, _query


def _hidden(target, since: date | None = DAY, **fields) -> Relation:
    source = uuid4()
    data = dict(
        relation_type="replaces",
        from_provision=source,
        to_provision=target,
        stated_in=source,
        status="documented",
        effective_from=since,
    )
    return Relation.model_validate(data | fields)


@pytest.mark.parametrize(
    ("since", "fields", "status"),
    [
        (DAY + timedelta(days=1), {}, "applicable"),
        (DAY, {}, "unverified"),
        (DAY - timedelta(days=1), {}, "unverified"),
        # As mesmas exigências de prova de uma substituição visível.
        (None, {}, "applicable"),
        (DAY, {"status": "unverified"}, "applicable"),
        (DAY, {"relation_type": "amends"}, "unverified"),
        (DAY + timedelta(days=1), {"relation_type": "amends"}, "applicable"),
        # Sem data ou com a relação por verificar, a alteração não pode ser afastada.
        (None, {"relation_type": "amends"}, "unverified"),
        (DAY, {"relation_type": "amends", "status": "unverified"}, "unverified"),
        # Uma referência sem prevalência documentada não afeta a norma.
        (DAY, {"relation_type": "refers_to"}, "applicable"),
    ],
)
def test_effect_date_and_proof(since: date | None, fields: dict, status: str) -> None:
    item = _item()
    report = assess(_config(item), _query(), [_hidden(item.id, since, **fields)])
    assert report.validity[item.id].status == status
    assert report.relations == [] and report.validity[item.id].replaced_by == []
    expected = "verified" if status == "applicable" else "unverified"
    assert report.provisions[0].evidence_status == expected


def test_other_reasons_take_priority() -> None:
    expired = _item(effective_until=DAY - timedelta(days=1), effective_from=date(2026, 9, 1))
    foreign = _item(scope={"phase": "1"})
    report = assess(
        _config(expired, foreign), _query(), [_hidden(expired.id), _hidden(foreign.id)]
    )
    assert report.validity[expired.id].reason == "after_end"
    assert report.validity[foreign.id].reason == "scope_mismatch"
    assert {p.evidence_status for p in report.provisions} == {"verified"}


def test_replaced_source_no_longer_proves_competence() -> None:
    # Com início desconhecido, a exceção da Fase 1 admitiria a prova com reserva.
    law = _item().instrument.model_copy(update={"instrument_type": "law"})
    source = _item(instrument=law, evidence_status="unverified")
    config = _config(source)
    config.services = [_proof(source.id)]
    assert assess(config, _query("act")).competence.status == "documented_one_service"
    report = assess(config, _query("act"), [_hidden(source.id)])
    assert report.competence.status == "not_documented"
    assert report.validity[source.id].reason == "unknown_start"


def test_reference_only_affects_the_provision_that_yields() -> None:
    item, hidden = _item(), uuid4()
    yields = _hidden(item.id, relation_type="refers_to", from_provision=hidden, prevails=hidden)
    wins = yields.model_copy(update={"prevails": item.id})
    reverse = _hidden(hidden, relation_type="refers_to", from_provision=item.id, prevails=hidden)
    for relation, status in ((yields, "unverified"), (wins, "applicable"), (reverse, "unverified")):
        assert assess(_config(item), _query(), [relation]).validity[item.id].status == status


def test_competence_is_only_affirmed_when_missing_evidence_cannot_change_it() -> None:
    own, hidden = _item(), _item()
    active = _config(own, hidden)
    active.services = [_proof(own.id, "a"), _proof(hidden.id, "b")]
    view = _config(own)
    view.services = [_proof(own.id, "a")]
    restricted = assess(view, _query("act"), (), active).competence
    # Igual, em todos os campos, à ausência de prova.
    assert restricted == assess(_config(own), _query("act")).competence
    assert (restricted.status, restricted.reason) == ("not_documented", "missing_proof")
    assert (restricted.services, restricted.proofs) == ([], [])

    # O mesmo resultado quando a segunda prova é visível e está por verificar.
    doubtful = _item(evidence_status="unverified")
    visible = _config(own, doubtful)
    visible.services = [_proof(own.id, "a"), _proof(doubtful.id, "b")]
    assert assess(visible, _query("act"), (), visible).competence == restricted
    # Com a dúvida esclarecida, a pluralidade é afirmada.
    clear = _config(own, doubtful.model_copy(update={"evidence_status": "verified"}))
    clear.services = visible.services
    assert assess(clear, _query("act"), (), clear).competence.services == ["a", "b"]



@pytest.mark.parametrize("restricted", [True, False])
@pytest.mark.parametrize(
    ("entry", "proof"),
    [
        ({"service_id": "a"}, {}),
        ({"matter": "other"}, {}),
        ({"intervention_kind": "determination"}, {}),
        ({"scope": {"phase": "1"}}, {}),
        ({"scope": {"phase": "3", "level": "x"}}, {}),
        ({"valid_until": DAY - timedelta(days=1)}, {}),
        ({"valid_from": DAY + timedelta(days=1)}, {}),
        ({}, {"scope": {"phase": "1"}}),
        ({}, {"effective_until": DAY - timedelta(days=1)}),
        ({}, {"effective_from": DAY + timedelta(days=1)}),
    ],
)
def test_irrelevant_proof_does_not_invalidate_a_single_service(
    entry: dict, proof: dict, restricted: bool
) -> None:
    state = "verified" if restricted else "unverified"
    own, other = _item(), _item(evidence_status=state, **proof)
    active = _config(own, other)
    active.services = [
        _proof(own.id, "a"),
        _proof(other.id, "b").model_copy(update=entry),
    ]
    view = active
    if restricted:
        view = _config(own)
        view.services = active.services[:1]
    result = assess(view, _query("act"), (), active).competence
    assert (result.status, result.services) == ("documented_one_service", ["a"])


@pytest.mark.parametrize("restricted", [True, False])
@pytest.mark.parametrize(
    ("dates", "counts"),
    [
        ({"effective_from": DAY}, True),
        ({"effective_from": DAY + timedelta(days=1)}, False),
        # Sem «effective_from», um aviso começa na publicação.
        ({"effective_from": None, "published_on": DAY}, True),
        ({"effective_from": None, "published_on": DAY + timedelta(days=1)}, False),
    ],
)
def test_proof_to_verify_only_counts_from_its_start(
    dates: dict, counts: bool, restricted: bool
) -> None:
    own, other = _item(), _item(evidence_status="unverified", **dates)
    active = _config(own, other)
    active.services = [_proof(own.id, "a"), _proof(other.id, "b")]
    view = active
    if restricted:
        view = _config(own)
        view.services = active.services[:1]
    result = assess(view, _query("act"), (), active).competence
    assert result.services == ([] if counts else ["a"])


@pytest.mark.parametrize("restricted", [True, False])
def test_entry_to_verify_only_counts_when_restricted(restricted: bool) -> None:
    """Regra do Momento 8 alterada no Momento 9 (Q1): a entrada restrita passa a contar."""
    own, other = _item(), _item()
    active = _config(own, other)
    active.services = [
        _proof(own.id, "a"),
        _proof(other.id, "b").model_copy(update={"status": "unverified"}),
    ]
    view = active
    if restricted:
        view = _config(own)
        view.services = active.services[:1]
    result = assess(view, _query("act"), (), active).competence
    if restricted:
        assert (result.status, result.reason) == ("not_documented", "missing_proof")
        assert result.services == [] and result.proofs == []
    else:
        assert (result.status, result.services) == ("documented_one_service", ["a"])


@pytest.mark.parametrize("authority", ["documented", "unverified"])
@pytest.mark.parametrize("kind", ["amends", "refers_to"])
@pytest.mark.parametrize(
    ("source", "facts", "status"),
    [
        ({}, {"phase": "3"}, "unverified"),
        ({"scope": {"phase": "1"}}, {"phase": "3"}, "applicable"),
        ({"scope": {"phase": "1"}}, {}, "unverified"),
        ({"scope": {"phase": "3"}}, {"phase": "3"}, "unverified"),
        ({"effective_until": DAY - timedelta(days=1)}, {}, "applicable"),
        ({"effective_from": DAY + timedelta(days=1)}, {}, "applicable"),
        # Prova por verificar: o âmbito alegado não basta para afastar a alteração.
        ({"scope": {"phase": "1"}, "evidence_status": "unverified"}, {"phase": "3"}, "unverified"),
        ({"published_on": None}, {}, "unverified"),
    ],
)
def test_restricted_change_only_counts_when_it_may_apply(
    kind: str, authority: Status, source: dict, facts: dict, status: str
) -> None:
    item = _item()
    instrument = item.instrument.model_copy(
        update={"authority_status": authority, "authority_source": "Estatuto fictício"}
    )
    change = _item(instrument=instrument, **source)
    relation = _hidden(
        item.id,
        relation_type=kind,
        from_provision=change.id,
        stated_in=change.id,
        prevails=change.id if kind == "refers_to" else None,
    )
    query = _query().model_copy(update={"facts": facts})
    report = assess(_config(item), query, [relation], sources=[item, change])
    assert report.validity[item.id].status == status
    assert str(change.id) not in report.model_dump_json()


def test_reference_without_demonstrated_effect_is_ignored() -> None:
    item, hidden = _item(), uuid4()
    relation = _hidden(
        item.id, relation_type="refers_to", from_provision=hidden, prevails=hidden
    )
    for update in ({"status": "unverified"}, {"stated_in": None}, {"prevails": None}):
        link = relation.model_copy(update=update)
        assert assess(_config(item), _query(), [link]).validity[item.id].status == "applicable"


@pytest.mark.parametrize("instrument_type", ["law", "regulation"])
@pytest.mark.parametrize("evidence", ["verified", "unverified"])
@pytest.mark.parametrize("kind", ["amends", "replaces"])
@pytest.mark.parametrize("inactive", [True, False])
def test_undated_proof_under_a_withheld_change_prevents_a_single_service(
    inactive: bool, kind: str, evidence: str, instrument_type: str
) -> None:
    """A segunda prova não tem data de início e a fonte da mudança não é visível."""
    instrument = _item().instrument.model_copy(update={"instrument_type": instrument_type})
    own, change = _item(), _item()
    undated = _item(instrument=instrument, evidence_status=evidence)
    relation = _hidden(
        undated.id, relation_type=kind, from_provision=change.id, stated_in=change.id
    )
    view = _config(own, undated)
    view.services = [_proof(own.id, "a"), _proof(undated.id, "b")]
    active = _config(own, undated) if inactive else _config(own, undated, change)
    active.services, active.relations = view.services, [relation]
    sources = [own, undated, change]

    # Sem a mudança, a exceção da Fase 1 admite a prova, com reserva.
    before = assess(view, _query("act"), (), view, sources).competence
    assert (before.services, before.reservations) == (["a", "b"], [undated.id])

    report = assess(view, _query("act"), [relation], active, sources)
    # Igual, em todos os campos, à ausência de prova.
    assert report.competence == assess(_config(own), _query("act")).competence
    assert report.competence.status == "not_documented"
    assert report.validity[undated.id].reason == "unknown_start"
    assert str(change.id) not in report.model_dump_json()


@pytest.mark.parametrize(
    ("relation", "change"),
    [
        ({"effective_from": DAY + timedelta(days=1)}, {}),
        ({"relation_type": "refers_to"}, {}),
        ({}, {"scope": {"phase": "1"}}),
        ({}, {"effective_until": DAY - timedelta(days=1)}),
    ],
)
def test_change_unrelated_to_the_request_keeps_an_undated_proof(
    relation: dict, change: dict
) -> None:
    law = _item().instrument.model_copy(update={"instrument_type": "law"})
    own, undated, source = _item(), _item(instrument=law), _item(**change)
    link = _hidden(
        undated.id,
        **{"relation_type": "amends", "from_provision": source.id, "stated_in": source.id}
        | relation,
    )
    config = _config(own, undated)
    config.services = [_proof(own.id, "a"), _proof(undated.id, "b")]
    active = config.model_copy(update={"relations": [link]})
    result = assess(config, _query("act"), [link], active, [own, undated, source]).competence
    assert (result.status, result.services) == ("documented_several_services", ["a", "b"])


@pytest.mark.parametrize("entry", [{"matter": "other"}, {"scope": {"phase": "1"}}])
def test_undated_proof_outside_the_request_keeps_the_single_service(entry: dict) -> None:
    law = _item().instrument.model_copy(update={"instrument_type": "law"})
    own, undated = _item(), _item(instrument=law)
    link = _hidden(undated.id)
    config = _config(own, undated)
    config.services = [
        _proof(own.id, "a"),
        _proof(undated.id, "b").model_copy(update=entry),
    ]
    active = config.model_copy(update={"relations": [link]})
    result = assess(config, _query("act"), [link], active).competence
    assert (result.status, result.services) == ("documented_one_service", ["a"])
