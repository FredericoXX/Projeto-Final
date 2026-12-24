"""Regras da secção 5.2 sobre uma configuração já autorizada. Sem I/O ou relógio."""

from collections import defaultdict
from uuid import UUID

from app.schemas.evidence import (
    Assessment,
    Competence,
    Competency,
    Configuration,
    EvidenceView,
    Inquiry,
    Precedence,
    PublishedProvision,
    Relation,
    Scope,
    Validity,
)


def _outside(scope: Scope, facts: Scope) -> bool:
    return any(facts[k] != v for k, v in scope.items() if k in facts)


def _confirmed(item: PublishedProvision) -> bool:
    return (
        item.confirmed_by is not None
        and item.confirmed_at is not None
        and item.evidence_status != "draft"
    )


def _in_effect(link: Relation, query: Inquiry) -> bool:
    return bool(
        link.status == "documented"
        and link.stated_in
        and link.effective_from
        and link.effective_from <= query.reference_date
    )


def validity(item: PublishedProvision, query: Inquiry, relations: list[Relation]) -> Validity:
    """A ordem dos testes é significativa. O prazo comunicado fica no texto."""
    missing = sorted(item.scope.keys() - query.facts.keys())
    start = item.start(item.instrument.instrument_type)
    when = query.reference_date
    replacements = sorted(
        {
            r.from_provision
            for r in relations
            if r.relation_type == "replaces" and r.to_provision == item.id and _in_effect(r, query)
        }
    )
    result = Validity(
        status="unverified", reason="unconfirmed", missing_facts=missing, replaced_by=replacements
    )
    if not _confirmed(item):
        return result
    if item.evidence_status == "unverified":
        result.reason = "unverified_evidence" if start else "unknown_start"
    elif _outside(item.scope, query.facts):
        result.status, result.reason = "out_of_scope", "scope_mismatch"
    elif not start:
        result.reason = "unknown_start"
    elif when < start:
        result.status, result.reason = "not_in_effect", "before_start"
    elif item.effective_until and when > item.effective_until:
        result.status, result.reason = "not_in_effect", "after_end"
    elif replacements:
        result.status, result.reason = "not_in_effect", "documented_replacement"
    else:
        result.status = "applicable"
        result.reason = (
            "in_effect"
            if item.effective_from
            else ("publication_date" if item.published_on else "signature_date")
        )
    return result


def precedence(
    items: dict[UUID, PublishedProvision],
    applicable: set[UUID],
    relations: list[Relation],
    query: Inquiry,
) -> Precedence:
    if len(applicable) < 2:
        return Precedence(status="not_applicable", reason="fewer_than_two_applicable")
    # Em caso de várias normas, a vencedora tem de prevalecer sobre todas as outras.
    wins: dict[UUID, set[UUID]] = defaultdict(set)
    sources: dict[UUID, set[UUID]] = defaultdict(set)
    for r in relations:
        if not (
            r.from_provision in applicable
            and r.to_provision in applicable
            and r.stated_in
            and _in_effect(r, query)
        ):
            continue
        authority = items[r.stated_in].instrument
        if authority.authority_status != "documented" or not authority.authority_source:
            continue
        winner = r.from_provision if r.relation_type == "amends" else r.prevails
        if winner is None:
            continue
        opponent = r.to_provision if winner == r.from_provision else r.from_provision
        wins[winner].add(opponent)
        sources[winner].add(r.stated_in)
    for winner, others in wins.items():
        if others == applicable - {winner} and not any(
            winner in wins.get(k, set()) for k in others
        ):
            return Precedence(
                status="established",
                reason="documented_priority",
                prevails=winner,
                sources=sorted(sources[winner]),
            )
    return Precedence(status="unverified", reason="no_unique_documented_priority")


def _supports(
    entry: Competency, source: PublishedProvision, state: Validity, query: Inquiry
) -> bool:
    day = query.reference_date
    for scope in (entry.scope, source.scope):
        if _outside(scope, query.facts) or scope.keys() - query.facts.keys():
            return False
    if (
        (entry.valid_from and day < entry.valid_from)
        or (entry.valid_until and day > entry.valid_until)
        or (source.effective_until and day > source.effective_until)
        or state.replaced_by
    ):
        return False
    # A exceção aprovada exige texto confirmado, competência expressa e início desconhecido.
    return state.status == "applicable" or (
        state.status == "unverified"
        and _confirmed(source)
        and source.start(source.instrument.instrument_type) is None
    )


def competence(
    entries: list[Competency],
    items: dict[UUID, PublishedProvision],
    states: dict[UUID, Validity],
    query: Inquiry,
) -> Competence:
    if not query.interventions:
        return Competence(status="not_applicable", reason="no_intervention")
    proofs = []
    coverage: dict[str, set[str]] = defaultdict(set)
    for entry in entries:
        source = entry.source_provision
        if (
            entry.status != "documented"
            or not source
            or source not in items
            or entry.matter != query.matter
            or entry.intervention_kind not in query.interventions
        ):
            continue
        if _supports(entry, items[source], states[source], query):
            proofs.append(entry)
            coverage[entry.service_id].add(entry.intervention_kind)
    missing = sorted(query.interventions - {proof.intervention_kind for proof in proofs})
    complete = sorted(k for k, kinds in coverage.items() if kinds == query.interventions)
    result = Competence(status="not_documented", reason="missing_proof", missing_kinds=missing)
    if not missing:
        result.services = complete or sorted(coverage)
        if len(complete) == 1:
            result.status, result.reason = "documented_one_service", "unique_coverage"
        else:
            result.status = "documented_several_services"
            result.reason = "multiple_complete_services" if complete else "shared_coverage"
    result.proofs = [p for p in proofs if not result.services or p.service_id in result.services]
    result.reservations = sorted(
        {
            p.source_provision
            for p in result.proofs
            if p.source_provision and states[p.source_provision].status == "unverified"
        }
    )
    return result


def assess(config: Configuration, query: Inquiry) -> Assessment:
    items = {p.id: p for p in config.provisions}
    selected = set(query.provision_ids) if query.provision_ids is not None else set(items)
    states = {key: validity(item, query, config.relations) for key, item in items.items()}
    applicable = {key for key, v in states.items() if key in selected and v.status == "applicable"}
    return Assessment(
        version=config.version,
        provisions=[EvidenceView.model_validate(p) for p in config.provisions if p.id in selected],
        validity={key: v for key, v in states.items() if key in selected},
        relations=[
            r
            for r in config.relations
            if r.from_provision in selected or r.to_provision in selected
        ],
        precedence=precedence(items, applicable, config.relations, query),
        competence=competence(config.services, items, states, query),
    )
