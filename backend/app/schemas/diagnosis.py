"""Diagnóstico de um pedido e registo de acesso, lidos pela futura política.

São dois objetos separados. O diagnóstico descreve o pedido e a evidência
admissível: cinco dimensões e dados complementares, cada valor com a sua base.
O registo de acesso só contém recusas efetivas de autorização. Nenhum dos dois
contém ações, regras ou condições derivadas pela política.

São objetos internos: nenhuma rota os devolve.
"""

from datetime import date
from typing import Annotated, Literal, Self
from uuid import UUID

from pydantic import Field, StringConstraints, model_validator

from app.institutional.contracts import InstitutionalAccessOutcome
from app.schemas.decision_catalog import Code
from app.schemas.evidence import (
    Contract,
    EvidenceView,
    Intervention,
    Label,
    SafeSupply,
    Validity,
)

DIAGNOSIS_SCHEMA_VERSION = "diagnosis_v2"
#: Código reservado: o que falta é saber qual das interpretações vale.
REQUEST_MEANING = "request_meaning"

Judgement = Literal["yes", "no", "undetermined"]
ConditionalJudgement = Literal["yes", "no", "undetermined", "not_applicable"]
ReplyState = Literal["supported", "unsupported", "undetermined"]
ConflictStatus = Literal["none", "apparent", "resolved", "unresolved"]
PrecedenceStatus = Literal["established", "unverified", "not_applicable"]
SufficiencyStatus = Literal["full", "separable_partial", "insufficient", "unresolved"]
CompetenceStatus = Literal[
    "not_applicable", "not_documented", "documented_one_service", "documented_several_services"
]
Distribution = Literal["single", "split", "tied", "partial", "none", "undetermined"]
Dimension = Literal["validity", "precedence", "sufficiency", "conflict", "ambiguity"]


class ObservedFact(Contract):
    """Facto fornecido por uma fonte autorizada, e não pelo texto do pedido."""

    code: Code
    label: Label
    value: Label


class DiagnosisRequest(Contract):
    text: Annotated[str, StringConstraints(strip_whitespace=True, min_length=1, max_length=1000)]
    language: str | None = None
    # Só as contas podem indicar a data. O público usa sempre a da instituição.
    reference_date: date | None = None
    observed_facts: list[ObservedFact] = []
    # Disposições que o próprio pedido refere diretamente.
    provision_ids: list[UUID] = []
    institutional_access: InstitutionalAccessOutcome | None = None

    @model_validator(mode="after")
    def check_facts(self) -> Self:
        codes = [fact.code for fact in self.observed_facts]
        if len(set(codes)) != len(codes) or REQUEST_MEANING in codes:
            raise ValueError("Repeated or reserved observed fact.")
        return self


class DiagnosisVersions(Contract):
    diagnosis_schema: str = DIAGNOSIS_SCHEMA_VERSION
    configuration: int
    provider: str
    model: str | None
    prompts: str


class FactRecord(Contract):
    code: Code
    label: str
    origin: Literal["observed", "stated", "unknown"]
    # Vários valores: o requerente limitou as hipóteses sem escolher uma.
    values: list[str] = []
    excerpt: str | None = None


class Interpretation(Contract):
    id: str
    label: str


class RequestContext(Contract):
    scope: Literal["within", "outside"]
    domain: str | None
    procedure: str | None
    matter: str | None
    reference_date: date
    reference_date_origin: Literal["institution_clock", "request"]
    facts: list[FactRecord]
    interpretations: list[Interpretation]


class PropositionBasis(Contract):
    """O que a evidência admissível afirma sobre uma afirmação do pedido."""

    id: str
    text: str
    provisions: list[UUID] = []
    observed_facts: list[str] = []


class Gap(Contract):
    reason: Literal["missing_fact", "unverified_evidence", "unresolved_conflict", "no_evidence"]
    # Quem a poderia suprir. Só o requerente responde por um facto do seu caso.
    closed_by: Literal["requester", "institution"]
    facts: list[str] = []


class ClaimRecord(Contract):
    id: str
    text: str
    core: bool
    interpretation: str | None
    sufficiency: SufficiencyStatus
    gap: Gap | None
    propositions: list[PropositionBasis]
    conflict: ConflictStatus
    conflicting: list[UUID] = []
    precedence: PrecedenceStatus
    prevails: UUID | None = None


class ReplySupport(Contract):
    value: str
    status: ReplyState
    # Conclusões que passariam a ser sustentadas com esta resposta.
    propositions: list[str] = []


class MissingFact(Contract):
    code: str
    label: str
    dependent_claims: list[str]
    replies: list[ReplySupport]
    safe_supply: SafeSupply
    reply_dependent_support: ConditionalJudgement
    removal_of_need: ConditionalJudgement
    changes_competence: bool


class Ambiguity(Contract):
    status: Literal["material", "not_material"]
    facts: list[str]


class AnswerForm(Contract):
    """Forma de responder sem esperar por uma resposta do requerente."""

    kind: Literal["supported_part", "alternatives"]
    claims: list[str]
    fact: str | None = None
    usefulness: Judgement
    safety: Judgement
    recognizability: ConditionalJudgement
    gap: str


class CompetenceGap(Contract):
    kind: Literal["missing_fact", "unverified_proof", "absent_proof", "undetermined"]
    fact: str | None = None
    provision: UUID | None = None
    service: str | None = None
    intervention: Intervention | None = None
    # Se pode alterar a conclusão, no pedido tal como está.
    decisive: bool


class CompetenceOutcome(Contract):
    """Resultado se o requerente desse estas respostas. ``None`` é outro valor."""

    replies: dict[str, str | None]
    status: CompetenceStatus
    services: list[str]


class Coverage(Contract):
    intervention: Intervention
    services: list[str]
    proofs: list[UUID]


class CompetenceBasis(Contract):
    """Explica o valor. Não é uma entrada das regras da política."""

    distribution: Distribution
    # ``settled``: nenhum elemento admissível por esclarecer altera o valor nem a
    # repartição entre vários serviços. Não afirma que não exista outra prova.
    conclusion: Literal["settled", "open"]
    # Só o que vale em todas as respostas plausíveis. Vazia, com vários serviços, se a
    # repartição depender por inteiro de um facto em falta.
    coverage: list[Coverage]
    reservations: list[UUID]
    gaps: list[CompetenceGap]
    outcomes: list[CompetenceOutcome]


class CompetenceRecord(Contract):
    status: CompetenceStatus
    services: list[str] = []
    basis: CompetenceBasis | None = None


class Diagnosis(Contract):
    versions: DiagnosisVersions
    request: RequestContext
    applicable_dimensions: list[Dimension]
    provisions: list[EvidenceView]
    validity: dict[UUID, Validity]
    claims: list[ClaimRecord]
    ambiguity: Ambiguity
    interventions: list[Intervention]
    competence: CompetenceRecord
    missing_facts: list[MissingFact]
    forms: list[AnswerForm]


RefusalGround = Literal["explicit_reference", "restricted_subject", "institutional_source"]


class Refusal(Contract):
    """Recusa efetiva, sem o recurso nem o seu identificador.

    ``explicit_reference`` não pode ser comunicada ao requerente: a resposta a
    uma disposição vedada é igual à de uma disposição inexistente.
    """

    ground: RefusalGround
    subject: Code | None = None
    claims: list[str] = Field(min_length=1)


class AccessRecord(Contract):
    # Não existe ``no``: o sistema não garante que nada esteja vedado.
    needed_item_unauthorized: Literal["yes", "not_established"]
    separable_answer: ConditionalJudgement
    refusals: list[Refusal]


class CompletedDiagnosis(Contract):
    status: Literal["completed"] = "completed"
    diagnosis: Diagnosis
    access: AccessRecord


class TechnicalFailure(Contract):
    """Não diz nada sobre a evidência e nunca equivale a uma abstenção."""

    status: Literal["technical_failure"] = "technical_failure"
    stage: Literal["analysis", "support", "judgement", "authorization"]
    code: str
    versions: DiagnosisVersions


type DiagnosisOutcome = CompletedDiagnosis | TechnicalFailure
