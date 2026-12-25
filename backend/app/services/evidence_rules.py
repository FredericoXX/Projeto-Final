"""Regras da secção 5.2 sobre uma configuração já autorizada. Sem I/O ou relógio."""

from collections import defaultdict
from collections.abc import Collection, Sequence
from datetime import date
from typing import Literal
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


def starts_later(item: PublishedProvision, day: date) -> bool:
    """A disposição ainda não vigora nesse dia, mesmo que a prova esteja por verificar."""
    start = item.start(item.instrument.instrument_type)
    return start is not None and day < start


def _in_effect(link: Relation, query: Inquiry) -> bool:
    return bool(
        link.status == "documented"
        and link.stated_in
        and link.effective_from
        and link.effective_from <= query.reference_date
    )


def _affected(link: Relation) -> tuple[UUID | None, UUID | None]:
    """(disposição que prevalece, disposição que cede), segundo a própria relação."""
    if link.relation_type != "refers_to":
        return link.from_provision, link.to_provision
    if not link.prevails or link.status != "documented" or not link.stated_in:
        return None, None  # simples remissão, sem efeito demonstrado
    if link.prevails == link.from_provision:
        return link.from_provision, link.to_provision
    return link.prevails, link.from_provision


def withheld_targets(
    withheld: Sequence[Relation],
    query: Inquiry,
    sources: Sequence[PublishedProvision],
    relations: Sequence[Relation],
) -> set[UUID]:
    """Disposições que uma relação vedada ao requerente pode afetar neste pedido.

    Uma substituição segue a regra das visíveis: só conta com prova e efeito. Uma
    alteração, ou uma remissão com prevalência documentada, só é afastada se for
    comprovadamente alheia ao pedido. A falta de data, de factos, de prova ou de
    autoridade não a afasta. ``sources`` só fornece âmbito, datas e estado.
    """
    items = {p.id: p for p in sources}
    links = [*relations, *withheld]
    targets = set()
    for r in withheld:
        winner, loser = _affected(r)
        if loser is None:
            continue
        if r.relation_type == "replaces":
            if _in_effect(r, query):
                targets.add(loser)
            continue
        if r.effective_from and r.effective_from > query.reference_date:
            continue
        source = items.get(winner) if winner else None
        if source is None or validity(source, query, links).status not in (
            "out_of_scope",
            "not_in_effect",
        ):
            targets.add(loser)
    return targets


def validity(
    item: PublishedProvision,
    query: Inquiry,
    relations: list[Relation],
    *,
    withheld: bool = False,
) -> Validity:
    """A ordem dos testes é significativa. O prazo comunicado fica no texto.

    ``withheld`` indica uma relação de acesso restrito que pode afetar o item. O motivo
    é o de qualquer prova por verificar: um código próprio revelaria a restrição.
    """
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
    elif withheld:
        result.reason = "unverified_evidence"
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


def _support(
    entry: Competency,
    source: PublishedProvision,
    state: Validity,
    query: Inquiry,
    withheld: bool,
) -> Literal["proof", "doubtful", "none"]:
    day = query.reference_date
    for scope in (entry.scope, source.scope):
        if _outside(scope, query.facts) or scope.keys() - query.facts.keys():
            return "none"
    if (
        (entry.valid_from and day < entry.valid_from)
        or (entry.valid_until and day > entry.valid_until)
        or starts_later(source, day)
        or (source.effective_until and day > source.effective_until)
        or state.replaced_by
    ):
        return "none"
    # Sem data de início, o motivo mantém-se ``unknown_start`` mesmo com uma relação vedada.
    if state.reason == "unverified_evidence" or (withheld and state.reason == "unknown_start"):
        return "doubtful"
    # A exceção aprovada exige texto confirmado, competência expressa e início desconhecido.
    if state.status == "applicable" or (
        not withheld
        and state.status == "unverified"
        and _confirmed(source)
        and source.start(source.instrument.instrument_type) is None
    ):
        return "proof"
    return "none"


def _conclude(proofs: Sequence[Competency], query: Inquiry) -> Competence:
    coverage: dict[str, set[str]] = defaultdict(set)
    for proof in proofs:
        coverage[proof.service_id].add(proof.intervention_kind)
    missing = sorted(query.interventions - {proof.intervention_kind for proof in proofs})
    if missing:
        return Competence(status="not_documented", reason="missing_proof", missing_kinds=missing)
    complete = sorted(k for k, kinds in coverage.items() if kinds == query.interventions)
    if len(complete) == 1:
        return Competence(
            status="documented_one_service", reason="unique_coverage", services=complete
        )
    return Competence(
        status="documented_several_services",
        reason="multiple_complete_services" if complete else "shared_coverage",
        services=complete or sorted(coverage),
    )


def competence(
    entries: list[Competency],
    items: dict[UUID, PublishedProvision],
    states: dict[UUID, Validity],
    query: Inquiry,
    withheld: Collection[UUID] = (),
    reference: Competence | None = None,
    unverified: Collection[UUID] = (),
) -> Competence:
    """Só afirma um serviço único se a prova duvidosa ou vedada não o alterar.

    ``reference`` é a conclusão com todas as fontes ativas. Serve apenas para
    comparar: o resultado só inclui provas que o requerente pode ver.
    ``unverified`` são as disposições cujas entradas por verificar contam como
    dúvida, tal como as entradas de uma disposição por verificar.
    """
    if not query.interventions:
        return Competence(status="not_applicable", reason="no_intervention")
    proofs, doubtful = [], []
    for entry in entries:
        source = entry.source_provision
        if (
            not source
            or (entry.status != "documented" and source not in unverified)
            or source not in items
            or entry.matter != query.matter
            or entry.intervention_kind not in query.interventions
        ):
            continue
        support = _support(entry, items[source], states[source], query, source in withheld)
        if support == "proof" and entry.status == "documented":
            proofs.append(entry)
        elif support != "none":
            doubtful.append(entry)
    result = _conclude(proofs, query)
    others = [_conclude([*proofs, *doubtful], query)] + ([reference] if reference else [])
    if result.status == "documented_one_service" and any(
        other.services != result.services for other in others
    ):
        # Igual à ausência total de prova: outra resposta revelaria a causa.
        return _conclude([], query)
    result.proofs = [p for p in proofs if not result.services or p.service_id in result.services]
    result.reservations = sorted(
        {
            p.source_provision
            for p in result.proofs
            if p.source_provision and states[p.source_provision].status == "unverified"
        }
    )
    return result


def _view(item: PublishedProvision, state: Validity) -> EvidenceView:
    view = EvidenceView.model_validate(item)
    if state.reason == "unverified_evidence":
        # Um texto «verified» com este motivo denunciaria a fonte restrita.
        view.evidence_status = "unverified"
    return view


def _reference_competence(
    active: Configuration,
    query: Inquiry,
    sources: Sequence[PublishedProvision],
    visible: Collection[UUID],
) -> Competence:
    items = {p.id: p for p in active.provisions}
    relations = [r for r in active.relations if r.references() <= items.keys()]
    inactive = [r for r in active.relations if not r.references() <= items.keys()]
    withheld = withheld_targets(inactive, query, sources, relations)
    states = {k: validity(p, query, relations, withheld=k in withheld) for k, p in items.items()}
    # Uma entrada restrita por verificar conta como dúvida. As visíveis mantêm a regra.
    return competence(
        active.services, items, states, query, withheld, unverified=items.keys() - set(visible)
    )


def assess(
    config: Configuration,
    query: Inquiry,
    withheld_relations: Sequence[Relation] = (),
    active: Configuration | None = None,
    sources: Sequence[PublishedProvision] = (),
) -> Assessment:
    """Avalia o que o requerente pode ver.

    ``withheld_relations`` são as relações retiradas pela autorização, ``active``
    a configuração com todas as fontes ativas e ``sources`` as disposições
    publicadas. Só impedem afirmar a vigência ou a competência: nunca entram no
    resultado.
    """
    withheld = withheld_targets(withheld_relations, query, sources, config.relations)
    items = {p.id: p for p in config.provisions}
    selected = set(query.provision_ids) if query.provision_ids is not None else set(items)
    states = {
        key: validity(item, query, config.relations, withheld=key in withheld)
        for key, item in items.items()
    }
    applicable = {key for key, v in states.items() if key in selected and v.status == "applicable"}
    return Assessment(
        version=config.version,
        provisions=[_view(p, states[p.id]) for p in config.provisions if p.id in selected],
        validity={key: v for key, v in states.items() if key in selected},
        relations=[
            r
            for r in config.relations
            if r.from_provision in selected or r.to_provision in selected
        ],
        precedence=precedence(items, applicable, config.relations, query),
        competence=competence(
            config.services,
            items,
            states,
            query,
            withheld,
            _reference_competence(active, query, sources, items) if active else None,
        ),
    )
