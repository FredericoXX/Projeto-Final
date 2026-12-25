"""Suficiência, conflito e efeito de cada resposta plausível. Sem I/O ou relógio.

O estimador diz o que cada fonte afirma. Estas regras decidem o que essa
afirmação vale: retiram o apoio de fontes fora de vigor ou por verificar,
classificam os conflitos e repetem a avaliação sob cada resposta possível.
"""

from collections import defaultdict
from collections.abc import Collection, Mapping, Sequence
from dataclasses import dataclass, field
from datetime import date
from functools import cache
from typing import TYPE_CHECKING, Literal
from uuid import UUID

from app.decision.estimators.diagnosis import ClaimDraft, EvidenceDraft
from app.schemas.diagnosis import (
    REQUEST_MEANING,
    AccessRecord,
    ClaimRecord,
    ConditionalJudgement,
    ConflictStatus,
    Gap,
    PrecedenceStatus,
    PropositionBasis,
    Refusal,
    ReplyState,
    SufficiencyStatus,
)
from app.schemas.evidence import Assessment, Inquiry, SafeSupply
from app.services.evidence_rules import assess, precedence

if TYPE_CHECKING:
    from app.services.evidence_service import AuthorizedView

#: ``conditional``: falta um facto. ``outside``: outro caso. ``ended``: fora de vigor.
type SupportState = Literal["yes", "unverified", "conditional", "outside", "ended"]
_LIVE: tuple[SupportState, ...] = ("yes", "unverified", "conditional")
_ORDER: tuple[ConflictStatus, ...] = ("none", "apparent", "resolved", "unresolved")


@dataclass(frozen=True)
class Support:
    """Uma fonte admitida que afirma uma proposição."""

    proposition: str
    extent: Literal["full", "partial"]
    provision: UUID | None = None
    observed: str | None = None
    conditions: Mapping[str, frozenset[str]] = field(default_factory=dict)


@dataclass(frozen=True)
class ClaimResult:
    sufficiency: SufficiencyStatus
    conflict: ConflictStatus
    precedence: PrecedenceStatus
    prevails: UUID | None
    conflicting: tuple[UUID, ...]
    #: Proposições em jogo: as sustentadas ou, sem apoio assente, as que estão em dúvida.
    propositions: tuple[str, ...]
    missing: frozenset[str]
    #: O conflito por resolver só existe por causa de fontes por verificar.
    unverified_conflict: bool = False

    @property
    def supported(self) -> bool:
        return self.sufficiency in ("full", "separable_partial")


@dataclass(frozen=True)
class ReplyResult:
    value: str
    status: ReplyState
    propositions: tuple[str, ...]


def _disjoint(left: Mapping[str, str], right: Mapping[str, str]) -> bool:
    return any(right.get(key, value) != value for key, value in left.items())


class ClaimRules:
    def __init__(
        self,
        view: "AuthorizedView",
        admitted: Sequence[UUID],
        day: date,
        claims: Sequence[ClaimDraft],
        evidence: EvidenceDraft,
        supports: Sequence[Support],
        denied: Collection[str],
    ) -> None:
        self.view = view
        self.admitted = list(admitted)
        self.day = day
        self.claims = {c.id: c for c in claims}
        self.denied = set(denied)
        self.items = {p.id: p for p in view.configuration.provisions}
        self.propositions = {p.id: p for p in evidence.propositions}
        self.supports: dict[str, list[Support]] = defaultdict(list)
        for support in supports:
            self.supports[support.proposition].append(support)
        self.incompatible = [(i.first, i.second) for i in evidence.incompatible]
        self.dependencies = {d.claim: set(d.facts) for d in evidence.dependencies}
        self._report = cache(self._assess)

    def _assess(self, facts: frozenset[tuple[str, str]]) -> Assessment:
        query = Inquiry(reference_date=self.day, facts=dict(facts))
        return assess(
            self.view.configuration, query, self.view.withheld, sources=self.view.sources
        )

    def report(self, facts: Mapping[str, str]) -> Assessment:
        known = {k: v for k, v in facts.items() if k != REQUEST_MEANING}
        return self._report(frozenset(known.items()))

    def _scope(self, support: Support) -> dict[str, str]:
        return self.items[support.provision].scope if support.provision else {}

    def _missing(self, claim: ClaimDraft, support: Support, facts: Mapping[str, str]) -> set[str]:
        wanted = self._scope(support).keys() | support.conditions.keys()
        if claim.interpretation:
            wanted |= {REQUEST_MEANING}
        return wanted - facts.keys()

    def _state(
        self, claim: ClaimDraft, support: Support, facts: Mapping[str, str]
    ) -> SupportState:
        if (
            (claim.interpretation and facts.get(REQUEST_MEANING, claim.interpretation)
             != claim.interpretation)
            or _disjoint(self._scope(support), facts)
            or any(k in facts and facts[k] not in v for k, v in support.conditions.items())
        ):
            return "outside"
        if support.provision:
            state = self.report(facts).validity[support.provision].status
            if state == "not_in_effect":
                return "ended"
            if state == "unverified":
                return "unverified"
        return "conditional" if self._missing(claim, support, facts) else "yes"

    def _prevails(self, winner: Support, loser: Support, facts: Mapping[str, str]) -> bool:
        if not winner.provision or not loser.provision or winner.provision == loser.provision:
            return False
        report = self.report(facts)
        pair = {winner.provision, loser.provision}
        if any(report.validity[key].status != "applicable" for key in pair):
            return False
        # Comparam-se só as duas disposições que se contradizem. Um terceiro
        # documento, concordante com uma delas, não impede a precedência.
        query = Inquiry(
            reference_date=self.day,
            facts={k: v for k, v in facts.items() if k != REQUEST_MEANING},
        )
        found = precedence(self.items, pair, self.view.configuration.relations, query)
        return found.status == "established" and found.prevails == winner.provision

    def _settle(
        self,
        first: str,
        second: str,
        pairs: Sequence[tuple[Support, Support]],
        facts: Mapping[str, str],
    ) -> tuple[str, UUID | None] | None:
        """Proposição que cede e a disposição que prevalece, se a precedência decidir."""
        for loser, matches in ((second, pairs), (first, [(b, a) for a, b in pairs])):
            # Cada fonte contrária tem de ceder perante alguma do outro lado.
            decisive = [(a, b) for a, b in matches if self._prevails(a, b, facts)]
            if decisive and {id(b) for _, b in decisive} == {id(b) for _, b in matches}:
                return loser, decisive[0][0].provision
        return None

    def evaluate(self, claim_id: str, facts: Mapping[str, str]) -> ClaimResult:
        claim = self.claims[claim_id]
        states = {
            name: [(s, self._state(claim, s, facts)) for s in self.supports[name]]
            for name, p in self.propositions.items()
            if p.claim == claim_id and claim_id not in self.denied
        }
        beaten: set[str] = set()
        conflict: ConflictStatus = "none"
        order: PrecedenceStatus = "not_applicable"
        prevails: UUID | None = None
        conflicting: set[UUID] = set()
        verified_conflict = False
        for first, second in self.incompatible:
            if first not in states or second not in states:
                continue
            left, right = states[first], states[second]
            pairs = [
                (a, b)
                for a, one in left
                for b, other in right
                if one in _LIVE
                and other in _LIVE
                and not _disjoint(self._scope(a), self._scope(b))
                and not any(
                    not a.conditions[k] & b.conditions[k]
                    for k in a.conditions.keys() & b.conditions.keys()
                )
            ]
            conflicting |= {s.provision for s, _ in [*left, *right] if s.provision}
            found: ConflictStatus
            if not pairs:
                ended = any(state == "ended" for _, state in [*left, *right])
                found = "resolved" if ended else "apparent"
            else:
                settled = self._settle(first, second, pairs, facts)
                if settled:
                    loser, prevails = settled
                    found = "resolved"
                    beaten.add(loser)
                    order = "established" if order == "not_applicable" else order
                else:
                    found, order = "unresolved", "unverified"
                    doubtful_sources = {
                        id(s) for s, state in [*left, *right] if state == "unverified"
                    }
                    verified = [
                        (a, b) for a, b in pairs if not {id(a), id(b)} & doubtful_sources
                    ]
                    verified_conflict |= bool(verified) and not self._settle(
                        first, second, verified, facts
                    )
            conflict = max(conflict, found, key=_ORDER.index)

        live = {
            name: [(s, state) for s, state in rows if state in _LIVE]
            for name, rows in states.items()
            if name not in beaten
        }
        held = {
            extent: tuple(
                sorted(
                    name
                    for name, rows in live.items()
                    if any(state == "yes" and s.extent == extent for s, state in rows)
                )
            )
            for extent in ("full", "partial")
        }
        doubtful = tuple(
            sorted(
                name
                for name, rows in live.items()
                if any(state == "unverified" for _, state in rows)
                or (conflict == "unresolved" and any(state == "yes" for _, state in rows))
            )
        )
        sufficiency: SufficiencyStatus
        if conflict == "unresolved":
            sufficiency, shown = "unresolved", doubtful
        elif held["full"]:
            sufficiency, shown = "full", tuple(sorted({*held["full"], *held["partial"]}))
        elif held["partial"]:
            sufficiency, shown = "separable_partial", held["partial"]
        elif doubtful:
            sufficiency, shown = "unresolved", doubtful
        else:
            sufficiency, shown = "insufficient", ()
        return ClaimResult(
            sufficiency=sufficiency,
            conflict=conflict,
            precedence=order,
            prevails=prevails if order == "established" else None,
            conflicting=tuple(sorted(conflicting)),
            unverified_conflict=conflict == "unresolved" and not verified_conflict,
            propositions=shown,
            missing=frozenset().union(
                *(
                    self._missing(claim, s, facts)
                    for rows in live.values()
                    for s, _ in rows
                )
            ),
        )

    def missing_facts(self, facts: Mapping[str, str]) -> dict[str, list[str]]:
        """Factos por conhecer e as afirmações que dependem de cada um."""
        found: dict[str, list[str]] = defaultdict(list)
        for claim_id, claim in self.claims.items():
            if claim_id in self.denied:
                continue
            names = set(self.evaluate(claim_id, facts).missing)
            names |= self.dependencies.get(claim_id, set())
            if claim.interpretation:
                names.add(REQUEST_MEANING)
            for name in names - facts.keys():
                found[name].append(claim_id)
        return dict(found)

    def values(self, fact: str) -> set[str]:
        """Valores que as próprias fontes admitidas distinguem para um facto."""
        found: set[str] = set()
        for rows in self.supports.values():
            for support in rows:
                found |= support.conditions.get(fact, frozenset())
                found |= {v for k, v in self._scope(support).items() if k == fact}
        return found

    def reply(
        self, fact: str, value: str, dependent: Sequence[str], facts: Mapping[str, str]
    ) -> ReplyResult:
        """Avalia as afirmações dependentes como se só esta resposta fosse dada."""
        given = dict(facts) | {fact: value}
        concerned = [
            c
            for c in dependent
            if fact != REQUEST_MEANING or self.claims[c].interpretation == value
        ]
        results = {c: self.evaluate(c, given) for c in concerned}
        core = [c for c in concerned if self.claims[c].core]
        status: ReplyState = "unsupported"
        if any(results[c].supported for c in core) or (
            concerned and all(r.supported for r in results.values())
        ):
            status = "supported"
        elif any(r.sufficiency == "unresolved" for r in results.values()):
            status = "undetermined"
        return ReplyResult(
            value=value,
            status=status,
            propositions=tuple(sorted({p for r in results.values() for p in r.propositions})),
        )

    def record(self, claim_id: str, facts: Mapping[str, str], open_facts: Collection[str]):
        claim, result = self.claims[claim_id], self.evaluate(claim_id, facts)
        return ClaimRecord(
            id=claim.id,
            text=claim.text,
            core=claim.core,
            interpretation=claim.interpretation,
            sufficiency=result.sufficiency,
            gap=_gap(result, open_facts),
            propositions=[
                PropositionBasis(
                    id=name,
                    text=self.propositions[name].text,
                    provisions=[s.provision for s in self.supports[name] if s.provision],
                    observed_facts=[s.observed for s in self.supports[name] if s.observed],
                )
                for name in self.propositions
                if self.propositions[name].claim == claim_id and claim_id not in self.denied
            ],
            conflict=result.conflict,
            conflicting=list(result.conflicting),
            precedence=result.precedence,
            prevails=result.prevails,
        )


def _gap(result: ClaimResult, open_facts: Collection[str]) -> Gap | None:
    """``open_facts``: factos em falta com, pelo menos, uma resposta sustentada."""
    if result.sufficiency == "full":
        return None
    if result.unverified_conflict:
        # ``conflict`` conserva a outra causa. Sem as fontes por verificar não haveria
        # conflito, pelo que este não está demonstrado.
        return Gap(reason="unverified_evidence", closed_by="institution")
    if result.conflict == "unresolved":
        return Gap(reason="unresolved_conflict", closed_by="institution")
    if open_facts:
        return Gap(reason="missing_fact", closed_by="requester", facts=sorted(open_facts))
    if result.sufficiency == "unresolved":
        return Gap(reason="unverified_evidence", closed_by="institution")
    return Gap(reason="no_evidence", closed_by="institution")


def reply_dependent_support(
    safe_supply: SafeSupply, replies: Sequence[ReplyResult], delimited: bool = True
) -> ConditionalJudgement:
    if safe_supply != "yes":
        return "not_applicable"
    states = {reply.status for reply in replies}
    if "supported" in states:
        return "yes"
    # Sem respostas delimitadas não é possível afirmar que nenhuma serviria.
    known = delimited and states and "undetermined" not in states
    return "no" if known else "undetermined"


def access_record(refusals: Sequence[Refusal], claims: Sequence[ClaimRecord]) -> AccessRecord:
    if not refusals:
        return AccessRecord(
            needed_item_unauthorized="not_established",
            separable_answer="not_applicable",
            refusals=[],
        )
    affected = {claim for refusal in refusals for claim in refusal.claims}
    states = {c.sufficiency for c in claims if c.id not in affected}
    separable: ConditionalJudgement = "no"
    if states & {"full", "separable_partial"}:
        separable = "yes"
    elif "unresolved" in states:
        separable = "undetermined"
    return AccessRecord(
        needed_item_unauthorized="yes", separable_answer=separable, refusals=list(refusals)
    )
