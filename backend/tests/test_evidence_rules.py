"""T5 a T11 e fronteiras das três regras determinísticas."""

from datetime import UTC, date, datetime
from uuid import UUID, uuid4

import pytest
from pydantic import ValidationError

from app.schemas.evidence import (
    Competency,
    Configuration,
    Inquiry,
    Instrument,
    Intervention,
    PublishedProvision,
    Relation,
)
from app.services.evidence_rules import assess, validity

NOW = datetime(2026, 9, 1, tzinfo=UTC)
DAY = date(2026, 10, 1)
ACTOR = uuid4()


def _item(**fields) -> PublishedProvision:
    data = dict(
        id=uuid4(),
        document_id=uuid4(),
        version_id=uuid4(),
        file_pages=[1],
        title="Exemplo",
        locator="Secção",
        kind="notice_section",
        text="Conteúdo",
        source_span=[(0, 8)],
        evidence_status="verified",
        confirmed_at=NOW,
        confirmed_by=ACTOR,
        instrument=Instrument(instrument_type="notice", issuing_body="Órgão fictício"),
        published_on=date(2026, 9, 15),
        version_number=1,
        checksum_sha256="a" * 64,
        access_roles=[],
    )
    return PublishedProvision.model_validate(data | fields)


def _config(*items: PublishedProvision) -> Configuration:
    return Configuration(
        version=1,
        published_at=NOW,
        published_by=ACTOR,
        provisions=list(items),
        relations=[],
        services=[],
        material_facts=["phase"],
        max_alternatives=3,
    )


def _proof(source: UUID, service: str = "student_desk", kind: Intervention = "act") -> Competency:
    return Competency(
        service_id=service,
        name=service,
        email="desk@example.org",
        intervention_kind=kind,
        scope={"phase": "3"},
        matter="enrollment",
        status="documented",
        source_provision=source,
    )


def _query(*kinds: Intervention) -> Inquiry:
    return Inquiry(
        reference_date=DAY, facts={"phase": "3"}, matter="enrollment", interventions=set(kinds)
    )


def test_t5_dates_and_scope() -> None:
    item = _item(
        instrument=Instrument(instrument_type="law", issuing_body="Órgão"),
        locator="Artigo 11.º-A",
        kind="article",
        scope={"academic_year": "2026/2027"},
        published_on=date(2026, 8, 13),
        effective_from=date(2026, 8, 14),
        effective_until=DAY,
    )
    query = Inquiry(reference_date=date(2026, 8, 13), facts=item.scope)
    assert validity(item, query, []).status == "not_in_effect"
    query.reference_date = date(2026, 8, 14)
    assert validity(item, query, []).status == "applicable"
    query.facts = {"academic_year": "2025/2026"}
    assert validity(item, query, []).status == "out_of_scope"
    query.facts = {}
    query.reference_date = DAY
    state = validity(item, query, [])
    assert state.status == "applicable" and state.missing_facts == ["academic_year"]
    query.reference_date = date(2026, 10, 2)
    assert validity(item, query, []).reason == "after_end"
    item.effective_from = None
    assert validity(item, query, []).status == "unverified"
    item.confirmed_at = None
    assert validity(item, query, []).reason == "unconfirmed"


def test_t6_window_end_is_not_expiry() -> None:
    item = _item(text="Matrícula de 16 a 30 de setembro.", scope={"phase": "3"})
    assert validity(item, _query(), []).status == "applicable"
    item.published_on = None
    item.signed_on = DAY
    assert validity(item, _query(), []).reason == "signature_date"
    assert assess(_config(item), _query()).precedence.status == "not_applicable"


def test_t7_t8_documented_relation_and_authority_required() -> None:
    first, second = _item(), _item(published_on=date(2026, 9, 30))
    config = _config(first, second)
    result = assess(config, _query())
    assert all(x.status == "applicable" for x in result.validity.values())
    assert result.precedence.status == "unverified"
    link = Relation(
        relation_type="refers_to",
        from_provision=second.id,
        to_provision=first.id,
        stated_in=second.id,
        effective_from=DAY,
        status="documented",
    )
    config.relations = [link]
    second.instrument = Instrument(
        instrument_type="notice",
        issuing_body="Órgão",
        authority_status="documented",
        authority_source="Regra A",
    )
    assert assess(config, _query()).precedence.status == "unverified"
    link.prevails = first.id
    result = assess(config, _query())
    assert result.precedence.status == "established" and result.precedence.prevails == first.id
    link.prevails = None
    link.relation_type = "amends"
    assert assess(config, _query()).precedence.prevails == second.id
    second.instrument.authority_status = "unverified"
    assert assess(config, _query()).precedence.status == "unverified"


def test_replacement_requires_documented_effect() -> None:
    old, new = _item(), _item()
    link = Relation(
        relation_type="replaces",
        from_provision=new.id,
        to_provision=old.id,
        effective_from=DAY,
        stated_in=new.id,
    )
    assert validity(old, _query(), [link]).status == "applicable"
    link.status = "documented"
    link.effective_from = date(2026, 10, 2)
    assert validity(old, _query(), [link]).status == "applicable"
    link.effective_from = DAY
    assert validity(old, _query(), [link]).replaced_by == [new.id]
    assert validity(old, _query(), [link]).status == "not_in_effect"
    with pytest.raises(ValidationError):
        Relation(
            relation_type="amends", from_provision=new.id, to_provision=old.id, status="documented"
        )


def test_t9_confirmation_without_start_can_only_prove_competence_with_reservation() -> None:
    source = _item(
        instrument=Instrument(instrument_type="regulation", issuing_body="Órgão"),
        evidence_status="unverified",
        kind="article",
    )
    cfg = _config(source)
    cfg.services = [_proof(source.id)]
    result = assess(cfg, _query("act"))
    assert result.validity[source.id].status == "unverified"
    assert result.competence.status == "documented_one_service"
    assert result.competence.reservations == [source.id]
    source.confirmed_at = None
    assert assess(cfg, _query("act")).competence.status == "not_documented"


def test_t10_contact_does_not_prove_competence() -> None:
    source = _item()
    cfg = _config(source)
    query = _query("resolve_uncertainty")
    entry = _proof(source.id, kind="resolve_uncertainty")
    entry.status = "unverified"
    cfg.services = [entry]
    assert assess(cfg, query).competence.status == "not_documented"
    entry.status = "documented"
    assert assess(cfg, query).competence.status == "documented_one_service"
    entry.valid_until = date(2026, 9, 30)
    assert assess(cfg, query).competence.status == "not_documented"
    entry.valid_until = DAY
    query.facts = {}
    assert assess(cfg, query).competence.status == "not_documented"
    assert assess(cfg, _query()).competence.status == "not_applicable"


def test_t11_partial_shared_and_multiple_complete_services() -> None:
    source = _item()
    cfg = _config(source)
    query = _query("determination", "act")
    cfg.services = [_proof(source.id, "a")]
    assert assess(cfg, query).competence.missing_kinds == ["determination"]
    cfg.services.append(_proof(source.id, "b", "determination"))
    shared = assess(cfg, query).competence
    assert shared.status == "documented_several_services" and shared.reason == "shared_coverage"
    cfg.services.append(_proof(source.id, "a", "determination"))
    one = assess(cfg, query).competence
    assert one.status == "documented_one_service" and one.services == ["a"]
    cfg.services.append(_proof(source.id, "b"))
    both = assess(cfg, query).competence
    assert both.status == "documented_several_services"
    assert both.reason == "multiple_complete_services" and both.services == ["a", "b"]
