"""Diagnóstico de um pedido: análise, autorização, pesquisa e avaliação.

Não escolhe nem sugere uma ação. Nenhuma rota o expõe. A transação termina antes
de cada chamada ao estimador, para não manter bloqueios durante uma chamada
externa. O acesso é confirmado de novo antes de entregar o resultado.
"""

import logging
from collections.abc import Callable, Mapping, Sequence
from dataclasses import dataclass
from datetime import date
from typing import Literal
from uuid import UUID

from sqlalchemy.orm import Session

from app.core.exceptions import ServiceUnavailableError, ValidationError
from app.core.language import resolve_language
from app.core.timezone import local_date
from app.decision.estimators.base import EstimationError, EstimatorUnavailableError
from app.decision.estimators.diagnosis import (
    AnalysisDraft,
    AnalysisInput,
    ClaimView,
    DiagnosisEstimator,
    EvidenceDraft,
    FactView,
    FormView,
    JudgementInput,
    SourceView,
    SupportInput,
    validate_analysis,
    validate_judgement,
    validate_support,
)
from app.models.institution import Institution
from app.models.user import User
from app.schemas.diagnosis import (
    REQUEST_MEANING,
    Ambiguity,
    AnswerForm,
    CompletedDiagnosis,
    Diagnosis,
    DiagnosisOutcome,
    DiagnosisRequest,
    DiagnosisVersions,
    Dimension,
    FactRecord,
    Interpretation,
    MissingFact,
    ReplySupport,
    RequestContext,
    TechnicalFailure,
)
from app.schemas.evidence import Configuration, Procedure, SafeSupply
from app.services import (
    access_record_service,
    evidence_service,
    provision_search_service,
    public_session_service,
)
from app.services.access_context import AccessContext, AuthenticatedAccess
from app.services.authorization_service import revalidate_actor
from app.services.diagnosis_competence import KnownFacts, diagnose_competence
from app.services.diagnosis_rules import (
    ClaimRules,
    ReplyResult,
    Support,
    access_record,
    reply_dependent_support,
)
from app.services.evidence_service import AuthorizedView
from app.services.fact_values import Spelling, uncovered
from app.services.institution_service import get_institution

logger = logging.getLogger(__name__)

#: Disposições por interpretação. Uma linha de calendário em falta passaria por
#: resposta sem apoio, e um calendário tem várias linhas por fase e por grupo.
MAX_SOURCES = 20
NOT_CONFIGURED_MESSAGE = "Diagnosis is not available for this institution yet."

type Stage = Literal["analysis", "support", "judgement", "authorization"]


@dataclass(frozen=True)
class _Requester:
    """Contexto relido em cada transação."""

    institution: Institution
    access: AccessContext
    user_id: UUID | None


def diagnose_authenticated(
    db: Session, user: User, request: DiagnosisRequest, estimator: DiagnosisEstimator
) -> DiagnosisOutcome:
    # Só identificadores: o objeto expira quando a primeira transação termina.
    user_id, institution_id = user.id, user.institution_id

    def open_() -> _Requester:
        actor = revalidate_actor(db, user_id=user_id, institution_id=institution_id)
        institution = get_institution(db, actor.institution_id)
        return _Requester(institution, AuthenticatedAccess(institution.id, actor.role), actor.id)

    return _diagnose(db, open_, request, estimator)


def diagnose_public(
    db: Session, token: str | None, request: DiagnosisRequest, estimator: DiagnosisEstimator
) -> DiagnosisOutcome:
    if request.reference_date or request.observed_facts or request.institutional_access:
        raise ValidationError("A public request cannot set the date or individual records.")

    def open_() -> _Requester:
        institution, access = public_session_service.resolve(db, token)
        return _Requester(institution, access, None)

    return _diagnose(db, open_, request, estimator)


class _Failure(Exception):
    def __init__(self, stage: Stage, code: str) -> None:
        self.stage = stage
        self.code = code


def _estimate[I, D](
    stage: Stage, call: Callable[[I], D], check: Callable[[D, I], None], given: I
) -> D:
    try:
        draft = call(given)
        check(draft, given)
    except EstimationError as exc:
        raise _Failure(stage, exc.reason_code) from exc
    except EstimatorUnavailableError as exc:
        raise _Failure(stage, "estimator_unavailable") from exc
    return draft


@dataclass(frozen=True)
class _Facts:
    """Factos do pedido, com a origem, e as opções de cada facto em falta."""

    records: list[FactRecord]
    single: dict[str, str]
    narrowed: dict[str, list[str]]
    configured: dict[str, list[str]]
    labels: dict[str, str]
    supply: dict[str, SafeSupply]
    spelling: Spelling

    def delimited(self, code: str) -> bool:
        """Se se conhecem todas as respostas possíveis: do pedido ou da configuração."""
        return code in self.narrowed or bool(self.configured.get(code))

    def plausible(self, code: str, distinguished: Sequence[str] | set[str]) -> list[str]:
        """Hipóteses do pedido ou opções configuradas e valores das fontes visíveis."""
        if code in self.narrowed:
            return self.narrowed[code]
        listed = self.configured.get(code, [])
        return [*listed, *sorted(set(distinguished) - set(listed))]


def _facts(
    request: DiagnosisRequest,
    analysis: AnalysisDraft,
    procedure: Procedure | None,
    spelling: Spelling,
) -> _Facts:
    observed = {f.code: f for f in request.observed_facts}
    stated = {f.code: f for f in analysis.facts}
    configured = {f.code: f for f in procedure.facts} if procedure else {}
    records = [
        FactRecord(
            code=f.code,
            label=f.label,
            origin="observed",
            values=[spelling.of(f.code, f.value)],
        )
        for f in request.observed_facts
    ]
    for code, fact in configured.items():
        if code in observed:
            continue  # um facto observado prevalece sobre o declarado
        said = stated.get(code)
        records.append(
            FactRecord(
                code=code,
                label=fact.label,
                origin="stated" if said else "unknown",
                values=[spelling.of(code, value) for value in said.values] if said else [],
                excerpt=said.excerpt if said else None,
            )
        )
    several = len(analysis.interpretations) > 1
    meaning = [i.id for i in analysis.interpretations] if several else []
    return _Facts(
        records=records,
        # Um valor fora das opções fica registado, mas não afasta nenhuma prova.
        single={
            r.code: r.values[0]
            for r in records
            if len(r.values) == 1 and spelling.lists(r.code, r.values[0])
        },
        narrowed={r.code: r.values for r in records if len(r.values) > 1},
        configured={c: f.options for c, f in configured.items()} | {REQUEST_MEANING: meaning},
        labels={r.code: r.label for r in records},
        supply={c: f.safe_supply for c, f in configured.items()} | {REQUEST_MEANING: "yes"},
        spelling=spelling,
    )


def _diagnose(
    db: Session,
    open_: Callable[[], _Requester],
    request: DiagnosisRequest,
    estimator: DiagnosisEstimator,
) -> DiagnosisOutcome:
    requester = open_()
    institution = requester.institution
    language = resolve_language(
        request.language,
        supported_languages=institution.supported_languages,
        fallback=institution.default_language,
    )
    day = request.reference_date or local_date(institution.timezone)
    institution_id = institution.id
    published = provision_search_service.searchable_configuration(db, institution_id)
    configuration_id, number = published.id, published.version
    config = evidence_service.load(db, institution_id, number)
    if not config.procedures:
        logger.warning("Diagnosis unavailable: ground=no_procedures institution=%s", institution_id)
        raise ServiceUnavailableError(NOT_CONFIGURED_MESSAGE)
    if uncovered(config.procedures, config.provisions, config.services):
        # Publicada antes desta exigência. Vale para todos os perfis, sem indicar o facto:
        # pode constar só do âmbito de uma fonte vedada.
        logger.warning(
            "Diagnosis unavailable: ground=scopes_not_covered institution=%s", institution_id
        )
        raise ServiceUnavailableError(NOT_CONFIGURED_MESSAGE)
    db.commit()

    identity = estimator.identity
    versions = DiagnosisVersions(
        configuration=number,
        provider=identity.provider,
        model=identity.model,
        prompts=identity.prompts,
    )
    try:
        return _run(
            db, open_, request, estimator, configuration_id, config, versions, language, day
        )
    except _Failure as failure:
        db.rollback()
        logger.warning("Diagnosis failed: stage=%s code=%s", failure.stage, failure.code)
        return TechnicalFailure(stage=failure.stage, code=failure.code, versions=versions)


def _run(
    db: Session,
    open_: Callable[[], _Requester],
    request: DiagnosisRequest,
    estimator: DiagnosisEstimator,
    configuration_id: UUID,
    config: Configuration,
    versions: DiagnosisVersions,
    language: str,
    day: date,
) -> CompletedDiagnosis:
    analysis = _estimate(
        "analysis",
        estimator.analyze,
        validate_analysis,
        AnalysisInput(
            text=request.text,
            language=language,
            reference_date=day,
            procedures=tuple(config.procedures),
            subjects=tuple(config.restricted_subjects),
        ),
    )
    procedure = next((p for p in config.procedures if p.code == analysis.procedure), None)
    facts = _facts(request, analysis, procedure, Spelling.configured(config.procedures))

    # O acesso decide-se antes da pesquisa.
    requester = open_()
    view = evidence_service.authorized_view(db, config, requester.access)
    refusals = access_record_service.refusals(requester.access, view, request, analysis)
    access_record_service.record(db, requester.access, requester.user_id, refusals)
    denied = {claim for refusal in refusals for claim in refusal.claims}
    allowed = [c for c in analysis.claims if c.id not in denied]
    admitted: list[UUID] = []
    if analysis.scope == "within" and allowed:
        wanted = {c.interpretation for c in allowed}
        visible = {p.id for p in view.configuration.provisions}
        admitted = [key for key in request.provision_ids if key in visible]
        for reading in analysis.interpretations:
            if None in wanted or reading.id in wanted:
                found = provision_search_service.search_view(
                    db,
                    view,
                    configuration_id=configuration_id,
                    institution_id=requester.access.institution_id,
                    query=reading.search_query,
                    language=language,
                    reference_date=day,
                    facts=facts.single,
                    top_k=MAX_SOURCES,
                    same_case=True,
                )
                admitted += [r.provision.id for r in found.results]
        admitted = list(dict.fromkeys(admitted))
    db.commit()

    evidence, supports = _evidence(
        estimator, request, analysis, facts, view, admitted, denied, language, day
    )
    rules = ClaimRules(view, admitted, day, analysis.claims, evidence, supports, denied)
    diagnosis = _assemble(
        estimator, request, analysis, procedure, facts, view, rules, versions, language, day
    )

    again = open_()
    current = evidence_service.authorized_view(db, config, again.access)
    if again.access != requester.access or current != view:
        raise _Failure("authorization", "access_changed")
    db.commit()
    return CompletedDiagnosis(
        diagnosis=diagnosis, access=access_record(refusals, diagnosis.claims)
    )


def _evidence(
    estimator: DiagnosisEstimator,
    request: DiagnosisRequest,
    analysis: AnalysisDraft,
    facts: _Facts,
    view: AuthorizedView,
    admitted: Sequence[UUID],
    denied: set[str],
    language: str,
    day: date,
) -> tuple[EvidenceDraft, list[Support]]:
    """Pede ao estimador o que cada fonte admitida afirma, com códigos locais."""
    items = {p.id: p for p in view.configuration.provisions}
    provisions = {f"P{n}": items[key] for n, key in enumerate(admitted, 1)}
    observed = {f"F{n}": f for n, f in enumerate(request.observed_facts, 1)}
    claims = tuple(c for c in analysis.claims if c.id not in denied)
    if analysis.scope == "outside" or not claims or not (provisions or observed):
        # Sem fontes não há nada a estimar. As dependências também ficam por afirmar.
        nothing = EvidenceDraft(propositions=[], supports=[], dependencies=[], incompatible=[])
        return nothing, []
    distinguished: dict[str, set[str]] = {}
    for item in provisions.values():
        for key, value in item.scope.items():
            distinguished.setdefault(key, set()).add(value)
    missing = [r.code for r in facts.records if r.code not in facts.single]
    missing += sorted(distinguished.keys() - facts.single.keys() - set(missing))
    draft = _estimate(
        "support",
        estimator.support,
        validate_support,
        SupportInput(
            text=request.text,
            language=language,
            reference_date=day,
            claims=claims,
            known_facts=tuple(
                FactView(r.code, r.label, tuple(r.values))
                for r in facts.records
                if r.code in facts.single
            ),
            missing_facts=tuple(
                FactView(
                    code,
                    facts.labels.get(code, code),
                    tuple(facts.plausible(code, distinguished.get(code, set()))),
                )
                for code in missing
            ),
            sources=tuple(
                SourceView(key, item.title, item.locator, item.text, item.scope)
                for key, item in provisions.items()
            )
            + tuple(
                SourceView(key, fact.label, fact.code, fact.value, {})
                for key, fact in observed.items()
            ),
        ),
    )
    return draft, [
        Support(
            proposition=s.proposition,
            extent=s.extent,
            provision=provisions[s.source].id if s.source in provisions else None,
            observed=observed[s.source].code if s.source in observed else None,
            conditions={
                c.fact: frozenset(facts.spelling.of(c.fact, value) for value in c.values)
                for c in s.conditions
            },
        )
        for s in draft.supports
    ]


def _assemble(
    estimator: DiagnosisEstimator,
    request: DiagnosisRequest,
    analysis: AnalysisDraft,
    procedure: Procedure | None,
    facts: _Facts,
    view: AuthorizedView,
    rules: ClaimRules,
    versions: DiagnosisVersions,
    language: str,
    day: date,
) -> Diagnosis:
    dependent = rules.missing_facts(facts.single)
    configured = [REQUEST_MEANING, *(r.code for r in facts.records)]
    order = [c for c in configured if c in dependent]
    order += sorted(dependent.keys() - set(order))
    replies = {
        code: [
            rules.reply(code, value, dependent[code], facts.single)
            for value in facts.plausible(code, rules.values(code))
        ]
        for code in order
    }
    helpful = {code for code in order if any(r.status == "supported" for r in replies[code])}
    claims = [
        rules.record(
            c.id, facts.single, {code for code in helpful if c.id in dependent[code]}
        )
        for c in analysis.claims
    ]

    texts = {name: p.text for name, p in rules.propositions.items()}
    labels = facts.labels | {REQUEST_MEANING: REQUEST_MEANING}
    names = {i.id: i.label for i in analysis.interpretations}
    waiting = {c for found in dependent.values() for c in found}
    part = [
        c.id
        for c in claims
        if c.sufficiency in ("full", "separable_partial") and c.id not in waiting
    ]
    forms = _forms(part, order, replies, rules, facts, texts, names)
    judgement = _estimate(
        "judgement",
        estimator.judge,
        validate_judgement,
        JudgementInput(
            text=request.text,
            language=language,
            reference_date=day,
            claims=tuple(
                ClaimView(
                    c.id,
                    c.text,
                    c.core,
                    c.sufficiency,
                    tuple(p.text for p in c.propositions),
                )
                for c in claims
            ),
            questions=tuple(
                FactView(
                    code,
                    labels.get(code, code),
                    tuple(names.get(r.value, r.value) for r in replies[code]),
                )
                for code in order
                if code in helpful
            ),
            forms=tuple(forms),
        ),
    )
    kinds = sorted(judgement.interventions)
    competence = diagnose_competence(
        view,
        day,
        analysis.matter,
        kinds,
        KnownFacts(facts.single, facts.narrowed, facts.configured),
    )
    decisive = {
        gap.fact: None
        for gap in (competence.basis.gaps if competence.basis else [])
        if gap.kind == "missing_fact" and gap.decisive and gap.fact
    }
    removed = {n.fact: n.removed for n in judgement.needs}
    missing = []
    for code in [*order, *(code for code in decisive if code not in order)]:
        supply = facts.supply.get(code, "undetermined")
        found = replies.get(code, [])
        missing.append(
            MissingFact(
                code=code,
                label=labels.get(code, code),
                dependent_claims=dependent.get(code, []),
                replies=[
                    ReplySupport(
                        value=r.value,
                        status=r.status,
                        propositions=list(r.propositions) if r.status == "supported" else [],
                    )
                    for r in found
                ],
                safe_supply=supply,
                reply_dependent_support=(
                    reply_dependent_support(supply, found, facts.delimited(code))
                    # Um facto que só muda o serviço não torna nenhuma afirmação sustentada.
                    if code in dependent or supply != "yes"
                    else "no"
                ),
                removal_of_need=(
                    removed[code] if kinds and code in helpful else "not_applicable"
                ),
                changes_competence=code in decisive,
            )
        )
    material = [
        m.code
        for m in missing
        if m.changes_competence
        or (m.code in replies and _material(replies[m.code], facts.delimited(m.code)))
    ]

    judged = {f.id: f for f in judgement.forms}
    incomplete = bool(kinds) or any(c.sufficiency != "full" for c in claims)
    report = rules.report(facts.single)
    admitted = set(rules.admitted)
    dimensions: list[tuple[Dimension, bool]] = [
        ("validity", bool(admitted)),
        ("precedence", any(c.precedence != "not_applicable" for c in claims)),
        ("sufficiency", True),
        ("conflict", any(c.conflict != "none" for c in claims)),
        ("ambiguity", True),
    ]
    return Diagnosis(
        versions=versions,
        request=RequestContext(
            scope=analysis.scope,
            domain=procedure.domain if procedure else None,
            procedure=analysis.procedure,
            matter=analysis.matter,
            reference_date=day,
            reference_date_origin="request" if request.reference_date else "institution_clock",
            facts=facts.records,
            interpretations=[
                Interpretation(id=i.id, label=i.label) for i in analysis.interpretations
            ],
        ),
        applicable_dimensions=[name for name, applies in dimensions if applies],
        provisions=[p for p in report.provisions if p.id in admitted],
        validity={k: v for k, v in report.validity.items() if k in admitted},
        claims=claims,
        ambiguity=Ambiguity(status="material" if material else "not_material", facts=material),
        interventions=kinds,
        competence=competence,
        missing_facts=missing,
        # Sem lacuna, a resposta completa não é uma forma alternativa de responder.
        forms=[
            AnswerForm(
                kind=form.kind,
                claims=part if form.fact is None else dependent[form.fact],
                fact=form.fact,
                usefulness=judged[form.id].usefulness,
                safety=judged[form.id].safety,
                recognizability=judged[form.id].recognizability or "not_applicable",
                gap=judged[form.id].gap,
            )
            for form in forms
            if incomplete
        ],
    )


def _forms(
    part: Sequence[str],
    order: Sequence[str],
    replies: Mapping[str, Sequence[ReplyResult]],
    rules: ClaimRules,
    facts: _Facts,
    texts: Mapping[str, str],
    names: Mapping[str, str],
) -> list[FormView]:
    """O que se poderia dizer sem perguntar. O número máximo pertence à política."""
    forms = []
    if part:
        content = [
            texts[name]
            for claim in part
            for name in rules.evaluate(claim, facts.single).propositions
        ]
        forms.append(FormView("supported_part", "supported_part", None, tuple(content)))
    for code in order:
        found = replies[code]
        # Sem todas as respostas, as alternativas passariam por completas.
        if not facts.delimited(code):
            continue
        if len(found) > 1 and all(r.status == "supported" for r in found):
            forms.append(
                FormView(
                    f"alternatives:{code}",
                    "alternatives",
                    code,
                    tuple(
                        f"{names.get(r.value, r.value)}: "
                        + "; ".join(texts[name] for name in r.propositions)
                        for r in found
                    ),
                )
            )
    return forms


def _material(replies: Sequence[ReplyResult], delimited: bool) -> bool:
    # Sem respostas delimitadas, não se pode afastar que o facto mude a conclusão.
    return not delimited or len({(r.status, r.propositions) for r in replies}) > 1
