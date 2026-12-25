"""Contratos de revisão e de consulta documental, independentes da política."""

from datetime import date, datetime
from typing import Annotated, Literal, Self
from uuid import UUID

from pydantic import (
    BaseModel,
    ConfigDict,
    Field,
    PositiveInt,
    StringConstraints,
    field_validator,
    model_validator,
)

from app.core.contact import normalize_contact_email, normalize_contact_url
from app.core.language import normalize_language_code
from app.core.permissions import ALLOWED_ROLES
from app.schemas.decision_catalog import Code

Label = Annotated[str, StringConstraints(strip_whitespace=True, min_length=1, max_length=500)]
InstrumentType = Literal["law", "regulation", "calendar", "notice"]
Status = Literal["documented", "unverified"]
Intervention = Literal["institutional_fact", "determination", "resolve_uncertainty", "act"]
SafeSupply = Literal["yes", "no", "undetermined"]
Span = tuple[int, int]
Scope = dict[Code, Label]


class Contract(BaseModel):
    model_config = ConfigDict(extra="forbid", from_attributes=True)


class Instrument(Contract):
    instrument_type: InstrumentType
    instrument_number: Label | None = None
    issuing_body: Label
    authority_status: Status = "unverified"
    authority_source: Label | None = None

    @model_validator(mode="after")
    def authority(self) -> Self:
        if self.authority_status == "documented" and not self.authority_source:
            raise ValueError("Documented authority requires a source.")
        return self


class ProvisionData(Contract):
    locator: Label
    kind: Literal["article", "paragraph", "calendar_row", "notice_section"]
    text: Annotated[str, StringConstraints(strip_whitespace=True, min_length=1)]
    source_span: list[Span] = Field(min_length=1)
    printed_pages: list[PositiveInt] = []
    target_instrument: Label | None = None
    introduced_by: UUID | None = None
    scope: Scope = {}
    published_on: date | None = None
    signed_on: date | None = None
    observed_on: date | None = None
    effective_from: date | None = None
    effective_until: date | None = None

    @model_validator(mode="after")
    def check_intervals(self) -> Self:
        if (
            self.effective_from
            and self.effective_until
            and self.effective_until < self.effective_from
        ):
            raise ValueError("Invalid effective interval.")
        end = 0
        for left, right in self.source_span:
            if left < end or right <= left:
                raise ValueError("Expected ordered, non-overlapping source spans.")
            end = right
        return self

    def start(self, instrument: InstrumentType) -> date | None:
        if instrument in ("calendar", "notice"):
            return self.effective_from or self.published_on or self.signed_on
        return self.effective_from


class Proposal(Contract):
    data: ProvisionData
    file_pages: list[int]
    introduced_by_locator: str | None = None


class Division(Contract):
    strategy: Literal["provision_v1"] = "provision_v1"
    proposals: list[Proposal]
    excluded_spans: list[Span]
    warnings: list[str]


class Review(Contract):
    data: ProvisionData
    confirm: bool = Field(default=False, strict=True)
    unverified: bool = False


class LocatedProvision(ProvisionData):
    id: UUID
    document_id: UUID
    version_id: UUID
    file_pages: list[int]
    evidence_status: Literal["draft", "verified", "unverified"]


class ProvisionRead(LocatedProvision):
    confirmed_by: UUID | None
    confirmed_at: datetime | None


class PublishedProvision(ProvisionRead):
    instrument: Instrument
    title: str
    version_number: int
    checksum_sha256: str
    access_roles: list[str]
    # Ausente nas configurações anteriores à Fase 2, que ficam vedadas ao público.
    is_public: bool = False


class Relation(Contract):
    relation_type: Literal["amends", "replaces", "refers_to"]
    from_provision: UUID
    to_provision: UUID | None = None
    external_instrument: Label | None = None
    stated_in: UUID | None = None
    prevails: UUID | None = None
    effective_from: date | None = None
    status: Status = "unverified"

    def references(self) -> set[UUID]:
        return {
            i for i in (self.from_provision, self.to_provision, self.stated_in, self.prevails) if i
        }

    @model_validator(mode="after")
    def check_relation(self) -> Self:
        if (
            bool(self.to_provision) == bool(self.external_instrument)
            or self.to_provision == self.from_provision
        ):
            raise ValueError("Expected one distinct target or an external instrument.")
        if self.status == "documented" and not self.stated_in:
            raise ValueError("Documented relations require a source.")
        if self.prevails and (
            self.prevails not in (self.from_provision, self.to_provision)
            or (self.relation_type != "refers_to" and self.prevails != self.from_provision)
        ):
            raise ValueError("Invalid prevailing provision.")
        return self


class Competency(Contract):
    service_id: Code
    name: Label
    email: str | None = None
    url: str | None = None
    intervention_kind: Intervention
    matter: Label
    scope: Scope = {}
    source_provision: UUID | None = None
    valid_from: date | None = None
    valid_until: date | None = None
    status: Status = "unverified"
    routing_limits: Label | None = None

    @field_validator("email")
    @classmethod
    def check_email(cls, value: str | None) -> str | None:
        return normalize_contact_email(value, field="email") if value is not None else None

    @field_validator("url")
    @classmethod
    def check_url(cls, value: str | None) -> str | None:
        return normalize_contact_url(value, field="url") if value is not None else None

    @model_validator(mode="after")
    def check_proof(self) -> Self:
        if self.status == "documented" and self.source_provision is None:
            raise ValueError("A service contact cannot prove competence.")
        if self.valid_from and self.valid_until and self.valid_until < self.valid_from:
            raise ValueError("Invalid competence interval.")
        return self


class ProcedureFact(Contract):
    """Facto material de um procedimento, pela ordem em que seria pedido."""

    code: Code
    label: Label
    # Vazia: só se distinguem os valores que constem das disposições visíveis.
    options: list[Label] = []
    # Se o requerente o conhece e perguntá-lo não expõe informação reservada.
    safe_supply: SafeSupply = "undetermined"

    @model_validator(mode="after")
    def check_options(self) -> Self:
        # Também corre ao ler versões guardadas. As grafias equivalentes são recusadas
        # na publicação, por ``fact_values.uncovered``, para não as tornar ilegíveis.
        if len(set(self.options)) != len(self.options):
            raise ValueError("Repeated option.")
        return self


class Procedure(Contract):
    code: Code
    label: Label
    domain: Code
    matters: list[Label] = Field(min_length=1)
    facts: list[ProcedureFact] = []


class RestrictedSubject(Contract):
    """Assunto que a instituição reserva. A designação tem de poder ser pública."""

    code: Code
    label: Label
    # Vazia: nenhum papel. O público nunca é autorizado.
    roles: list[str] = []

    @model_validator(mode="after")
    def check_roles(self) -> Self:
        if len(set(self.roles)) != len(self.roles) or not set(self.roles) <= ALLOWED_ROLES:
            raise ValueError("Repeated or unknown role.")
        return self


class Publication(Contract):
    provision_ids: list[UUID] = Field(min_length=1)
    relations: list[Relation] = []
    services: list[Competency] = []
    material_facts: list[Code]
    max_alternatives: PositiveInt = 3
    procedures: list[Procedure] = []
    restricted_subjects: list[RestrictedSubject] = []

    @model_validator(mode="after")
    def check_members(self) -> Self:
        if len(set(self.provision_ids)) != len(self.provision_ids) or len(
            set(self.material_facts)
        ) != len(self.material_facts):
            raise ValueError("Repeated provision or material fact.")
        identities: dict[str, tuple[str, str | None, str | None]] = {}
        for service in self.services:
            contact = (service.name, service.email, service.url)
            if identities.setdefault(service.service_id, contact) != contact:
                raise ValueError("Inconsistent service identity.")
        return self

    @model_validator(mode="after")
    def check_procedures(self) -> Self:
        for codes in (
            [p.code for p in self.procedures],
            [s.code for s in self.restricted_subjects],
            *([f.code for f in p.facts] for p in self.procedures),
        ):
            if len(set(codes)) != len(codes):
                raise ValueError("Repeated procedure, fact or restricted subject.")
        known = {f.code for p in self.procedures for f in p.facts}
        if not known <= set(self.material_facts) or "request_meaning" in known:
            raise ValueError("Procedure facts must be listed as material facts.")
        return self


class Version(Contract):
    version: int
    published_by: UUID
    published_at: datetime


class Configuration(Version):
    provisions: list[PublishedProvision]
    relations: list[Relation]
    services: list[Competency]
    material_facts: list[str]
    max_alternatives: int
    procedures: list[Procedure] = []
    restricted_subjects: list[RestrictedSubject] = []


class Inquiry(Contract):
    reference_date: date
    facts: Scope = {}
    # Só se comparam disposições da mesma questão, identificadas por quem consulta.
    provision_ids: list[UUID] | None = Field(default=None, min_length=1)
    matter: Label | None = None
    interventions: set[Intervention] = set()

    @model_validator(mode="after")
    def check_matter(self) -> Self:
        if self.interventions and self.matter is None:
            raise ValueError("Interventions require a matter.")
        return self


class Validity(Contract):
    status: Literal["unverified", "out_of_scope", "not_in_effect", "applicable"]
    reason: str
    missing_facts: list[str] = []
    replaced_by: list[UUID] = []


class Precedence(Contract):
    status: Literal["established", "unverified", "not_applicable"]
    reason: str
    prevails: UUID | None = None
    sources: list[UUID] = []


class Competence(Contract):
    status: Literal[
        "not_applicable", "not_documented", "documented_one_service", "documented_several_services"
    ]
    reason: str
    services: list[str] = []
    proofs: list[Competency] = []
    missing_kinds: list[Intervention] = []
    reservations: list[UUID] = []


class EvidenceView(LocatedProvision):
    """O resultado não inclui a identidade do revisor nem a lista de papéis."""

    instrument: Instrument
    title: str
    version_number: int


class Assessment(Contract):
    version: int
    provisions: list[EvidenceView]
    validity: dict[UUID, Validity]
    relations: list[Relation]
    precedence: Precedence
    competence: Competence


class ProvisionSearch(Contract):
    """Pedido público. A data é sempre a do servidor, no fuso da instituição."""

    query: Annotated[
        str, StringConstraints(strip_whitespace=True, min_length=1, max_length=1000)
    ]
    language: str | None = None
    top_k: Annotated[int, Field(ge=1, le=20)] = 5
    facts: Scope = {}

    @field_validator("language")
    @classmethod
    def check_language(cls, value: str | None) -> str | None:
        return normalize_language_code(value) if value is not None else None


class AccountProvisionSearch(ProvisionSearch):
    reference_date: date | None = None


class ProvisionResult(Contract):
    # `related` substitui ou altera uma disposição encontrada, sem ter de
    # corresponder ela própria aos termos da pesquisa.
    origin: Literal["match", "related"]
    score: float | None
    provision: EvidenceView
    validity: Validity


class ProvisionSearchResult(Contract):
    configuration_version: int
    reference_date: date
    language: str
    results: list[ProvisionResult]
    relations: list[Relation]
