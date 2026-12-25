"""Base da competência: distribuição, conclusão e lacunas. Sem I/O ou relógio.

Reaplica a regra de competência existente a cada resposta plausível e a cada
conjunto de provas visíveis por verificar que possa vir a ser confirmado: confirmar
só uma pode mudar o serviço, mesmo que confirmar todas não mude. As respostas são
as opções que a instituição configurou, também para os factos que nenhuma prova
visível usa, e os valores das provas visíveis.

Tudo o que é devolvido vem do que o requerente pode ver. As provas restritas só
atuam através da salvaguarda de ``evidence_rules.competence``. Se ela alterar algum
resultado, o registo é neutro: mostrar o resto denunciaria a causa.
"""

from collections import defaultdict
from collections.abc import Collection, Mapping, Sequence
from dataclasses import dataclass, field
from datetime import date
from itertools import combinations as combine
from itertools import product
from math import prod
from typing import TYPE_CHECKING
from uuid import UUID

from app.schemas.diagnosis import (
    REQUEST_MEANING,
    CompetenceBasis,
    CompetenceGap,
    CompetenceOutcome,
    CompetenceRecord,
    CompetenceStatus,
    Coverage,
    Distribution,
)
from app.schemas.evidence import (
    Competence,
    Competency,
    Configuration,
    Inquiry,
    Intervention,
    PublishedProvision,
    Relation,
)
from app.services.evidence_rules import assess, starts_later, validity, withheld_targets

if TYPE_CHECKING:
    from app.services.evidence_service import AuthorizedView

#: Limite de avaliações (respostas x conjuntos de provas por verificar). Acima dele,
#: a conclusão fica em aberto.
MAX_COMBINATIONS = 256
#: Um valor que nenhuma prova visível cobre. Nunca sai deste módulo.
_OTHER = "\x00other"

type Value = tuple[CompetenceStatus, tuple[str, ...]]
type Cover = frozenset[tuple[str, Intervention]]
#: O valor e, com vários serviços, os tipos de intervenção que cada um cobre.
type Key = tuple[Value, Cover]


@dataclass(frozen=True)
class KnownFacts:
    """``single``: valor conhecido. ``narrowed``: hipóteses indicadas no pedido.

    ``options`` são as opções configuradas pela instituição, por facto.
    """

    single: Mapping[str, str] = field(default_factory=dict)
    narrowed: Mapping[str, Sequence[str]] = field(default_factory=dict)
    options: Mapping[str, Sequence[str]] = field(default_factory=dict)

    @property
    def open_meaning(self) -> bool:
        """Há várias interpretações do pedido por esclarecer.

        O assunto e as intervenções são registados uma só vez, e nada demonstra que
        sejam comuns a todas.
        """
        return len(self.options.get(REQUEST_MEANING, ())) > 1

    def excludes(self, scope: Mapping[str, str]) -> bool:
        return any(
            (k in self.single and self.single[k] != v)
            or (k in self.narrowed and v not in self.narrowed[k])
            for k, v in scope.items()
        )


def _may_change(
    link: Relation, query: Inquiry, items: Mapping[UUID, PublishedProvision], links: list[Relation]
) -> UUID | None:
    """Disposição visível que a relação pode retirar ou alterar neste pedido.

    Uma substituição documentada e em efeito já retira a prova pela regra da
    vigência. Uma simples remissão, uma relação futura e uma alteração de uma fonte
    comprovadamente alheia ao pedido não têm efeito.
    """
    if link.effective_from and link.effective_from > query.reference_date:
        return None
    if link.relation_type == "replaces":
        settled = link.status == "documented" and link.effective_from
        return None if settled else link.to_provision
    winner, loser = link.from_provision, link.to_provision
    if link.relation_type == "refers_to":
        if link.prevails is None:
            return None
        if link.prevails != link.from_provision:
            winner, loser = link.prevails, link.from_provision
    source = items.get(winner)
    if source and validity(source, query, links).status in ("out_of_scope", "not_in_effect"):
        return None
    return loser


def _cover(result: Competence) -> Cover:
    return frozenset((p.service_id, p.intervention_kind) for p in result.proofs)


def _key(result: Competence) -> Key:
    # Um serviço único cobre tudo. Sem competência documentada, não há repartição a comparar.
    several = result.status == "documented_several_services"
    return (result.status, tuple(result.services)), _cover(result) if several else frozenset()


@dataclass(frozen=True)
class _Doubt:
    entry: Competency
    source: UUID


class _Evaluator:
    def __init__(
        self,
        view: "AuthorizedView",
        day: date,
        matter: str,
        kinds: frozenset[Intervention],
        facts: KnownFacts,
    ) -> None:
        self.view = view
        self.day = day
        self.matter = matter
        self.kinds = kinds
        self.facts = facts
        self.items = {p.id: p for p in view.configuration.provisions}
        # Só as entradas sobre este pedido: as restantes não alteram a regra.
        self.relevant = [
            (entry, source)
            for entry in view.configuration.services
            if (source := self._source(entry)) is not None and self._applies(entry, source)
        ]

    def _source(self, entry: Competency) -> PublishedProvision | None:
        return self.items.get(entry.source_provision) if entry.source_provision else None

    def _applies(self, entry: Competency, source: PublishedProvision) -> bool:
        if (
            entry.matter != self.matter
            or entry.intervention_kind not in self.kinds
            or self.facts.excludes(entry.scope)
            or self.facts.excludes(source.scope)
            or (entry.valid_from and self.day < entry.valid_from)
            or (entry.valid_until and self.day > entry.valid_until)
            or starts_later(source, self.day)
            or (source.effective_until and self.day > source.effective_until)
        ):
            return False
        state = validity(source, self.query({}), self.view.configuration.relations)
        return state.status in ("applicable", "unverified") and not state.replaced_by

    def query(self, replies: Mapping[str, str]) -> Inquiry:
        return Inquiry(
            reference_date=self.day,
            facts=dict(self.facts.single) | dict(replies),
            matter=self.matter,
            interventions=set(self.kinds),
        )

    def affected(self, replies: Mapping[str, str]) -> set[UUID]:
        """Disposições que uma relação visível deixa em dúvida com estas respostas."""
        query, links = self.query(replies), self.view.configuration.relations
        found = {_may_change(link, query, self.items, links) for link in links}
        return {key for key in found if key}

    def doubts(self) -> list[_Doubt]:
        """Provas visíveis cuja entrada, disposição ou relação está por esclarecer.

        Uma prova sem data de início mantém o motivo ``unknown_start`` quando uma relação
        vedada a afeta. A regra retira-a na mesma, e por isso também é uma dúvida.
        """
        query, config = self.query({}), self.view.configuration
        report = assess(config, query, self.view.withheld, sources=self.view.sources)
        withheld = withheld_targets(
            self.view.withheld, query, self.view.sources, config.relations
        )
        affected = self.affected({})
        return [
            _Doubt(entry, source.id)
            for entry, source in self.relevant
            if entry.status == "unverified"
            or report.validity[source.id].reason == "unverified_evidence"
            or source.id in withheld
            or source.id in affected
        ]

    def options(self) -> dict[str, list[str]]:
        """Respostas plausíveis de cada facto em falta que consta das provas visíveis."""
        found: dict[str, set[str]] = defaultdict(set)
        sources = {source.id for _, source in self.relevant}
        related = [
            self.items[key].scope
            for link in self.view.configuration.relations
            if link.references() & sources
            for key in link.references() - sources
            if key in self.items
        ]
        scopes = [scope for entry, source in self.relevant for scope in (entry.scope, source.scope)]
        for scope in [*scopes, *related]:
            for key, value in scope.items():
                if key not in self.facts.single:
                    found[key].add(value)
        result = {}
        for key, values in sorted(found.items()):
            if key in self.facts.narrowed:
                result[key] = list(self.facts.narrowed[key])
            elif self.facts.options.get(key):
                listed = list(self.facts.options[key])
                result[key] = listed + sorted(values - set(listed))
            else:
                result[key] = [*sorted(values), _OTHER]
        return result

    def unused(self, used: Collection[str]) -> dict[str, list[str]]:
        """Factos em falta que a instituição configurou e nenhuma prova visível usa."""
        return {
            key: list(self.facts.narrowed.get(key, values))
            for key, values in sorted(self.facts.options.items())
            if values and key != REQUEST_MEANING and key not in {*used, *self.facts.single}
        }

    def settled_proofs(self, doubts: Sequence[_Doubt]) -> Competence:
        """Só com as provas que não suscitam dúvida nem dependem de um facto em falta."""
        doubtful = [doubt.entry for doubt in doubts]
        config = self.view.configuration
        clear = config.model_copy(
            update={"services": [s for s in config.services if s not in doubtful]}
        )
        return assess(
            clear, self.query({}), self.view.withheld, sources=self.view.sources
        ).competence

    def supporting(
        self, combinations: Sequence[Mapping[str, str]], doubts: Sequence[_Doubt]
    ) -> Competence:
        """Provas que sustentam o valor registado, sem confirmar nenhuma dúvida.

        Uma prova só em dúvida com certas respostas conta nas outras. Se a repartição entre
        os serviços mudar com a resposta, fica só a cobertura comum a todas: nenhuma
        repartição específica vale para o pedido tal como está.
        """
        found = [self.evaluate(r, doubts, frozenset(), protected=False) for r in combinations]
        common = frozenset.intersection(*(_cover(result) for result in found))
        proofs = [
            proof
            for result in found
            for proof in result.proofs
            if (proof.service_id, proof.intervention_kind) in common
        ]
        sources = {proof.source_provision for proof in proofs}
        # O empate exige que cada serviço cubra tudo em todas as respostas.
        base = next((r for r in found if r.reason == "shared_coverage"), found[0])
        return base.model_copy(
            update={
                "proofs": proofs,
                "reservations": sorted(
                    {key for result in found for key in result.reservations if key in sources}
                ),
            }
        )

    def evaluate(
        self,
        replies: Mapping[str, str],
        doubts: Sequence[_Doubt],
        confirmed: frozenset[int],
        *,
        protected: bool,
    ) -> Competence:
        """Resultado se só as provas ``confirmed`` se confirmassem.

        Com ``protected``, aplica a salvaguarda das provas restritas, como ``evaluate``.
        """
        clear = {doubts[i].source for i in confirmed}
        accepted = [doubts[i].entry for i in confirmed]
        affected = self.affected(replies)
        dropped = [
            doubt.entry
            for i, doubt in enumerate(doubts)
            if i not in confirmed and doubt.source in affected
        ]
        withheld = [r for r in self.view.withheld if not r.references() & clear]
        removed = [r for r in self.view.withheld if r.references() & clear]

        def hypothesis(config: Configuration) -> Configuration:
            return config.model_copy(
                update={
                    "services": [
                        s.model_copy(update={"status": "documented"}) if s in accepted else s
                        for s in config.services
                        if s not in dropped
                    ],
                    "provisions": [
                        p.model_copy(update={"evidence_status": "verified"}) if p.id in clear else p
                        for p in config.provisions
                    ],
                    "relations": [r for r in config.relations if r not in removed],
                }
            )

        return assess(
            hypothesis(self.view.configuration),
            self.query(replies),
            withheld,
            hypothesis(self.view.active) if protected else None,
            self.view.sources,
        ).competence


def _distribution(result: Competence, kinds: frozenset[Intervention]) -> Distribution:
    if result.status == "documented_one_service":
        return "single"
    if result.status == "documented_several_services":
        return "split" if result.reason == "shared_coverage" else "tied"
    return "none" if set(result.missing_kinds) == kinds else "partial"


def _coverage(result: Competence, kinds: frozenset[Intervention]) -> list[Coverage]:
    rows = []
    for kind in sorted(kinds):
        proofs = [p for p in result.proofs if p.intervention_kind == kind]
        if proofs:
            rows.append(
                Coverage(
                    intervention=kind,
                    services=sorted({p.service_id for p in proofs}),
                    proofs=sorted({p.source_provision for p in proofs if p.source_provision}),
                )
            )
    return rows


def _undetermined() -> CompetenceRecord:
    """Nenhuma causa visível explica o resultado: não se indica serviço nem prova."""
    return CompetenceRecord(
        status="not_documented",
        basis=CompetenceBasis(
            distribution="undetermined",
            conclusion="open",
            coverage=[],
            reservations=[],
            gaps=[CompetenceGap(kind="undetermined", decisive=True)],
            outcomes=[],
        ),
    )


def diagnose_competence(
    view: "AuthorizedView",
    day: date,
    matter: str | None,
    interventions: Sequence[Intervention],
    facts: KnownFacts,
) -> CompetenceRecord:
    if not interventions:
        return CompetenceRecord(status="not_applicable")
    if matter is None:
        return _undetermined()
    kinds = frozenset(interventions)
    rules = _Evaluator(view, day, matter, kinds, facts)
    doubts = rules.doubts()
    options = rules.options()
    unused = rules.unused(options)
    answers = prod(len(values) for values in [*options.values(), *unused.values()])
    exceeded = answers * 2 ** len(doubts) > MAX_COMBINATIONS
    combinations = _replies({} if exceeded else options)
    # Conjuntos de provas por verificar que podem vir a ser confirmadas.
    subsets = [
        frozenset(chosen)
        for size in range(1 if exceeded else len(doubts) + 1)
        for chosen in combine(range(len(doubts)), size)
    ]
    rows: list[dict[frozenset[int], Key]] = []
    for replies in combinations:
        row = {s: _key(rules.evaluate(replies, doubts, s, protected=False)) for s in subsets}
        rows.append(row)
        for other in _replies({} if exceeded else unused):
            for subset in subsets:
                found = rules.evaluate(replies | other, doubts, subset, protected=True)
                if _key(found) != row[subset]:
                    return _undetermined()

    first = _value(rows[0])
    agreed = not exceeded and not facts.open_meaning and all(_value(row) == first for row in rows)
    documented = first[0] != "not_documented"
    kept = agreed and documented
    settled = kept and len({key for row in rows for key in row.values()}) == 1

    def fact_matters(name: str) -> bool:
        groups: dict[tuple[str, ...], set[tuple[Key, ...]]] = defaultdict(set)
        for replies, row in zip(combinations, rows, strict=True):
            groups[tuple(v for k, v in replies.items() if k != name)].add(tuple(row.values()))
        return any(len(results) > 1 for results in groups.values())

    def doubt_matters(index: int) -> bool:
        return exceeded or any(
            row[subset] != row[subset | {index}]
            for row in rows
            for subset in subsets
            if index not in subset
        )

    gaps = [
        CompetenceGap(kind="missing_fact", fact=name, decisive=exceeded or fact_matters(name))
        for name in options
    ]
    if facts.open_meaning:
        gaps.append(CompetenceGap(kind="missing_fact", fact=REQUEST_MEANING, decisive=True))
    gaps += [
        CompetenceGap(
            kind="unverified_proof",
            provision=doubt.source,
            service=doubt.entry.service_id,
            intervention=doubt.entry.intervention_kind,
            decisive=doubt_matters(index),
        )
        for index, doubt in enumerate(doubts)
    ]
    proved = {entry.intervention_kind for entry, _ in rules.relevant}
    gaps += [
        CompetenceGap(kind="absent_proof", intervention=kind, decisive=True)
        for kind in sorted(kinds - proved)
    ]
    if not kept and not any(gap.decisive for gap in gaps):
        return _undetermined()

    # As provas do valor registado. Se este ficar em aberto, só o que já está assente.
    base = rules.supporting(combinations, doubts) if kept else rules.settled_proofs(doubts)
    decisive = {gap.fact for gap in gaps if gap.kind == "missing_fact" and gap.decisive}
    outcomes: dict[tuple[str, ...], CompetenceOutcome] = {}
    for replies, row in zip(combinations, rows, strict=True):
        shown = {k: v for k, v in replies.items() if k in decisive}
        if shown and not facts.open_meaning:
            status, services = _value(row)
            outcomes[tuple(shown.values())] = CompetenceOutcome(
                replies={k: None if v == _OTHER else v for k, v in shown.items()},
                status=status,
                services=list(services),
            )
    return CompetenceRecord(
        status=first[0] if kept else "not_documented",
        services=list(first[1]) if kept else [],
        basis=CompetenceBasis(
            distribution=_distribution(base, kinds),
            conclusion="settled" if settled else "open",
            coverage=_coverage(base, kinds),
            reservations=base.reservations,
            gaps=gaps,
            outcomes=list(outcomes.values()),
        ),
    )


def _replies(options: Mapping[str, Sequence[str]]) -> list[dict[str, str]]:
    return [dict(zip(options, values, strict=True)) for values in product(*options.values())]


def _value(row: Mapping[frozenset[int], Key]) -> Value:
    """Valor de uma resposta. Um serviço único exige que nenhuma dúvida o altere."""
    first, _ = row[frozenset()]
    if first[0] == "documented_several_services" or len(set(row.values())) == 1:
        return first
    return "not_documented", ()
