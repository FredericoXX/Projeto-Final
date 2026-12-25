"""Contrato do estimador do diagnóstico.

O estimador só produz o que exige interpretar texto. A vigência, a precedência,
a competência e o acesso vêm das regras. Há três etapas:

1. ``analyze``: o pedido, sem evidência.
2. ``support``: o que cada fonte admitida afirma sobre cada afirmação do pedido.
3. ``judge``: a intervenção necessária e as formas de responder sem perguntar,
   depois de as regras determinarem o que está sustentado.

Uma saída que viole o contrato é uma falha técnica (:class:`EstimationError`).
Não é corrigida nem completada. Este módulo não importa nenhum SDK.
"""

from collections import Counter
from collections.abc import Collection, Iterable
from dataclasses import dataclass
from datetime import date
from typing import Literal, Protocol

from pydantic import BaseModel, ConfigDict

from app.core.text_normalization import fold_value
from app.decision.estimators.base import EstimationError
from app.schemas.diagnosis import REQUEST_MEANING, Judgement, SufficiencyStatus
from app.schemas.evidence import Intervention, Procedure, RestrictedSubject

MAX_INTERPRETATIONS = 4
MAX_CLAIMS = 8
MAX_TEXT_CHARS = 500


class Draft(BaseModel):
    """Sem valores por omissão: um campo em falta é uma saída inválida."""

    model_config = ConfigDict(extra="forbid", strict=True)


# --- Etapa 1 ---------------------------------------------------------------


class InterpretationDraft(Draft):
    id: str
    label: str
    search_query: str


class ClaimDraft(Draft):
    id: str
    text: str
    core: bool
    #: Só quando a afirmação pertence a uma das várias interpretações.
    interpretation: str | None
    #: Depende de um registo individual do requerente.
    requires_record: bool


class StatedFactDraft(Draft):
    code: str
    values: list[str]
    excerpt: str


class SubjectDraft(Draft):
    code: str
    excerpt: str
    claims: list[str]


class AnalysisDraft(Draft):
    scope: Literal["within", "outside"]
    procedure: str | None
    matter: str | None
    facts: list[StatedFactDraft]
    interpretations: list[InterpretationDraft]
    claims: list[ClaimDraft]
    restricted_subjects: list[SubjectDraft]


@dataclass(frozen=True)
class AnalysisInput:
    text: str
    language: str
    reference_date: date
    procedures: tuple[Procedure, ...]
    subjects: tuple[RestrictedSubject, ...]


# --- Etapa 2 ---------------------------------------------------------------


class PropositionDraft(Draft):
    id: str
    claim: str
    text: str


class ConditionDraft(Draft):
    fact: str
    values: list[str]


class SupportDraft(Draft):
    proposition: str
    source: str
    extent: Literal["full", "partial"]
    #: Condições do texto que não constam do âmbito registado da disposição.
    conditions: list[ConditionDraft]


class DependencyDraft(Draft):
    claim: str
    facts: list[str]


class IncompatibilityDraft(Draft):
    first: str
    second: str


class EvidenceDraft(Draft):
    propositions: list[PropositionDraft]
    supports: list[SupportDraft]
    dependencies: list[DependencyDraft]
    incompatible: list[IncompatibilityDraft]


@dataclass(frozen=True)
class SourceView:
    """O que o estimador vê de uma fonte admitida, com um identificador local."""

    id: str
    title: str
    locator: str
    text: str
    scope: dict[str, str]


@dataclass(frozen=True)
class FactView:
    code: str
    label: str
    values: tuple[str, ...]


@dataclass(frozen=True)
class SupportInput:
    text: str
    language: str
    reference_date: date
    claims: tuple[ClaimDraft, ...]
    known_facts: tuple[FactView, ...]
    missing_facts: tuple[FactView, ...]
    sources: tuple[SourceView, ...]


# --- Etapa 3 ---------------------------------------------------------------


class FormDraft(Draft):
    id: str
    usefulness: Judgement
    safety: Judgement
    #: Só para alternativas; ``null`` nas restantes.
    recognizability: Judgement | None
    gap: str


class NeedDraft(Draft):
    fact: str
    removed: Judgement


class JudgementDraft(Draft):
    interventions: list[Intervention]
    needs: list[NeedDraft]
    forms: list[FormDraft]


@dataclass(frozen=True)
class ClaimView:
    id: str
    text: str
    core: bool
    sufficiency: SufficiencyStatus
    #: O que a evidência afirma, mesmo quando não chega para sustentar.
    propositions: tuple[str, ...]


@dataclass(frozen=True)
class FormView:
    id: str
    kind: Literal["supported_part", "alternatives"]
    fact: str | None
    content: tuple[str, ...]


@dataclass(frozen=True)
class JudgementInput:
    text: str
    language: str
    reference_date: date
    claims: tuple[ClaimView, ...]
    #: Factos em falta com, pelo menos, uma resposta sustentada.
    questions: tuple[FactView, ...]
    forms: tuple[FormView, ...]


@dataclass(frozen=True)
class DiagnosisEstimatorIdentity:
    provider: str
    model: str | None
    prompts: str


class DiagnosisEstimator(Protocol):
    @property
    def identity(self) -> DiagnosisEstimatorIdentity: ...

    def analyze(self, request: AnalysisInput) -> AnalysisDraft: ...

    def support(self, request: SupportInput) -> EvidenceDraft: ...

    def judge(self, request: JudgementInput) -> JudgementDraft: ...


# --- Validação -------------------------------------------------------------


def _unique(values: Iterable[str]) -> bool:
    return all(count == 1 for count in Counter(values).values())


def _listed(values: Iterable[str], options: Iterable[str]) -> bool:
    """Se todos os valores constam das opções, em qualquer grafia equivalente."""
    return set(map(fold_value, values)) <= set(map(fold_value, options))


def _texts(*values: str) -> bool:
    return all(value.strip() and len(value) <= MAX_TEXT_CHARS for value in values)


def _quoted(excerpt: str, text: str) -> bool:
    return bool(excerpt.strip()) and " ".join(excerpt.casefold().split()) in " ".join(
        text.casefold().split()
    )


def validate_analysis(draft: AnalysisDraft, request: AnalysisInput) -> None:
    procedure = next((p for p in request.procedures if p.code == draft.procedure), None)
    facts = {f.code: f for f in procedure.facts} if procedure else {}
    readings = {i.id for i in draft.interpretations}
    claims = {c.id for c in draft.claims}
    subjects = {s.code for s in request.subjects}
    several = len(readings) > 1
    valid = (
        (procedure is not None or draft.procedure is None)
        and (draft.matter is None or (procedure is not None and draft.matter in procedure.matters))
        and 1 <= len(draft.interpretations) <= MAX_INTERPRETATIONS
        and 1 <= len(draft.claims) <= MAX_CLAIMS
        and _unique(i.id for i in draft.interpretations)
        and _unique(c.id for c in draft.claims)
        and _unique(f.code for f in draft.facts)
        and _unique(s.code for s in draft.restricted_subjects)
        and all(_texts(i.id, i.label, i.search_query) for i in draft.interpretations)
        # Uma pesquisa só com pontuação passaria por ausência de fontes.
        and all(any(map(str.isalnum, i.search_query)) for i in draft.interpretations)
        and all(_texts(c.id, c.text) for c in draft.claims)
        and any(c.core for c in draft.claims)
        and all(
            c.interpretation is None or (several and c.interpretation in readings)
            for c in draft.claims
        )
        and all(
            f.code in facts
            and f.values
            and _unique(map(fold_value, f.values))
            and _texts(*f.values)
            and (not facts[f.code].options or _listed(f.values, facts[f.code].options))
            and _quoted(f.excerpt, request.text)
            for f in draft.facts
        )
        and all(
            s.code in subjects
            and s.claims
            and set(s.claims) <= claims
            and _quoted(s.excerpt, request.text)
            for s in draft.restricted_subjects
        )
        and (draft.scope == "outside" or procedure is not None)
    )
    if not valid:
        raise EstimationError("invalid_analysis")


def validate_support(draft: EvidenceDraft, request: SupportInput) -> None:
    claims = {c.id for c in request.claims}
    sources = {s.id for s in request.sources}
    propositions = {p.id: p.claim for p in draft.propositions}
    options = {f.code: set(f.values) for f in request.missing_facts}
    known = {f.code: set(f.values) for f in request.known_facts}

    def condition(item: ConditionDraft) -> bool:
        allowed = options.get(item.fact)
        return (
            (allowed is not None or item.fact in known)
            and item.fact != REQUEST_MEANING
            and bool(item.values)
            and _texts(*item.values)
            and (not allowed or _listed(item.values, allowed))
        )

    valid = (
        _unique(p.id for p in draft.propositions)
        and all(_texts(p.id, p.text) and p.claim in claims for p in draft.propositions)
        and {s.proposition for s in draft.supports} == set(propositions)
        and all(s.source in sources for s in draft.supports)
        and _unique(f"{s.proposition}\n{s.source}" for s in draft.supports)
        and all(
            _unique(c.fact for c in s.conditions) and all(condition(c) for c in s.conditions)
            for s in draft.supports
        )
        and _unique(d.claim for d in draft.dependencies)
        and all(
            d.claim in claims and d.facts and set(d.facts) <= options.keys() - {REQUEST_MEANING}
            for d in draft.dependencies
        )
        and all(
            i.first != i.second
            and i.first in propositions
            and propositions[i.first] == propositions.get(i.second)
            for i in draft.incompatible
        )
    )
    if not valid:
        raise EstimationError("invalid_support")


def validate_judgement(draft: JudgementDraft, request: JudgementInput) -> None:
    kinds = {f.id: f.kind for f in request.forms}

    def same(found: Iterable[str], expected: Collection[str]) -> bool:
        return sorted(found) == sorted(expected)

    valid = (
        _unique(draft.interventions)
        and same((n.fact for n in draft.needs), [f.code for f in request.questions])
        and same((f.id for f in draft.forms), list(kinds))
        and all(
            _texts(f.gap)
            and (f.recognizability is not None) == (kinds[f.id] == "alternatives")
            for f in draft.forms
        )
    )
    if not valid:
        raise EstimationError("invalid_judgement")
