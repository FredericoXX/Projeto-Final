"""Publicação atómica e leitura da evidência por instituição e versão."""

from typing import NamedTuple
from uuid import UUID

from sqlalchemy import func, select
from sqlalchemy.orm import Session

from app.core.config import settings
from app.core.exceptions import ConflictError, NotFoundError, ValidationError
from app.core.text_normalization import normalize_text
from app.models.document import Document
from app.models.document_version import DocumentVersion
from app.models.evidence import (
    EvidenceConfiguration,
    Provision,
    ProvisionFragment,
    ProvisionRelation,
    ServiceCatalog,
)
from app.models.public_access import AccessRefusal
from app.models.user import User
from app.schemas.evidence import (
    Assessment,
    Competency,
    Configuration,
    Inquiry,
    Instrument,
    Procedure,
    ProvisionRead,
    Publication,
    PublishedProvision,
    Relation,
    RestrictedSubject,
    Version,
)
from app.services.access_context import AccessContext, AuthenticatedAccess
from app.services.authorization_service import revalidate_actor
from app.services.document_chunking_service import chunk_text
from app.services.evidence_rules import assess
from app.services.fact_values import uncovered
from app.services.provision_service import manager


def _snapshot(
    db: Session, actor: User, data: Publication
) -> list[tuple[PublishedProvision, str]]:
    """Disposições a publicar, cada uma com o idioma do seu documento."""
    ids = set(data.provision_ids)
    sources = db.execute(
        select(Provision, DocumentVersion, Document)
        .select_from(Provision)
        .join(DocumentVersion, DocumentVersion.id == Provision.version_id)
        .join(Document, Document.id == Provision.document_id)
        .where(
            Provision.id.in_(ids),
            Provision.institution_id == actor.institution_id,
            DocumentVersion.institution_id == actor.institution_id,
            Document.institution_id == actor.institution_id,
        )
        .order_by(Provision.id)
        .with_for_update(read=True)
    ).all()
    if len(sources) != len(ids):
        raise NotFoundError("Provision not found.")
    for link in data.relations:
        if not link.references() <= ids:
            raise ValidationError("Relation outside the publication.")
    for service in data.services:
        if service.source_provision and service.source_provision not in ids:
            raise ValidationError("Service source outside the publication.")
    snapshot = []
    for item, version, doc in sources:
        if (
            item.evidence_status == "draft"
            or not item.confirmed_at
            or not item.confirmed_by
            or version.processing_status != "processed"
            or not doc.is_active
        ):
            raise ConflictError("Publication requires confirmed provisions from active documents.")
        if item.introduced_by and item.introduced_by not in ids:
            raise ValidationError("Include the introducing article.")
        published = PublishedProvision(
            **ProvisionRead.model_validate(item).model_dump(),
            title=doc.title,
            instrument=Instrument.model_validate(doc),
            access_roles=doc.access_roles,
            is_public=doc.is_public,
            version_number=version.version_number,
            checksum_sha256=version.checksum_sha256,
        )
        snapshot.append((published, doc.language))
    return snapshot


def _fragments(text: str) -> list[str]:
    """Texto confirmado inteiro ou, se exceder o limite, dividido para pesquisa."""
    size = settings.document_chunk_size_chars
    if len(text) <= size:
        return [text]
    return [c.content for c in chunk_text(text, size, settings.document_chunk_overlap_chars)]


def publish(db: Session, user: User, data: Publication) -> Version:
    # O lock exclusivo da instituição serializa a numeração e a revisão concorrente.
    actor = manager(db, user, writing=True)
    items = _snapshot(db, actor, data)
    # Só o gestor, que já vê estas fontes, recebe o erro.
    if missing := uncovered(data.procedures, [p for p, _ in items], data.services):
        raise ValidationError(
            f"Every scope value must be an option of its procedures, spelled alike: {missing}."
        )
    previous = db.scalar(
        select(func.max(EvidenceConfiguration.version)).where(
            EvidenceConfiguration.institution_id == actor.institution_id
        )
    )
    config = EvidenceConfiguration(
        institution_id=actor.institution_id,
        version=(previous or 0) + 1,
        published_by=actor.id,
        provisions=[p.model_dump(mode="json") for p, _ in items],
        material_facts=data.material_facts,
        max_alternatives=data.max_alternatives,
        procedures=[p.model_dump(mode="json") for p in data.procedures],
        restricted_subjects=[s.model_dump(mode="json") for s in data.restricted_subjects],
    )
    db.add(config)
    db.flush()
    # Na mesma transação: uma versão nova nunca fica visível sem fragmentos.
    pieces = [(p, language, part) for p, language in items for part in _fragments(p.text)]
    for position, (item, language, content) in enumerate(pieces):
        db.add(
            ProvisionFragment(
                configuration_id=config.id,
                institution_id=actor.institution_id,
                provision_id=item.id,
                position=position,
                title=item.title,
                locator=item.locator,
                language=language,
                content=content,
                normalized_content=normalize_text(content),
            )
        )
    for r in data.relations:
        db.add(
            ProvisionRelation(
                configuration_id=config.id, institution_id=actor.institution_id, **r.model_dump()
            )
        )
    for s in data.services:
        db.add(
            ServiceCatalog(
                configuration_id=config.id, institution_id=actor.institution_id, **s.model_dump()
            )
        )
    result = Version.model_validate(config)
    db.commit()
    return result


def versions(db: Session, user: User) -> list[Version]:
    actor = manager(db, user)
    rows = db.scalars(
        select(EvidenceConfiguration)
        .where(EvidenceConfiguration.institution_id == actor.institution_id)
        .order_by(EvidenceConfiguration.version.desc())
    )
    return [Version.model_validate(row) for row in rows]


def load(db: Session, institution_id: UUID, number: int) -> Configuration:
    config = db.scalar(
        select(EvidenceConfiguration).where(
            EvidenceConfiguration.institution_id == institution_id,
            EvidenceConfiguration.version == number,
        )
    )
    if not config:
        raise NotFoundError("Evidence configuration not found.")
    links = db.scalars(
        select(ProvisionRelation)
        .where(
            ProvisionRelation.institution_id == institution_id,
            ProvisionRelation.configuration_id == config.id,
        )
        .order_by(ProvisionRelation.id)
    )
    services = db.scalars(
        select(ServiceCatalog)
        .where(
            ServiceCatalog.institution_id == institution_id,
            ServiceCatalog.configuration_id == config.id,
        )
        .order_by(ServiceCatalog.service_id, ServiceCatalog.intervention_kind, ServiceCatalog.id)
    )
    return Configuration(
        **Version.model_validate(config).model_dump(),
        material_facts=config.material_facts,
        max_alternatives=config.max_alternatives,
        procedures=[Procedure.model_validate(p) for p in config.procedures],
        restricted_subjects=[
            RestrictedSubject.model_validate(s) for s in config.restricted_subjects
        ],
        provisions=[PublishedProvision.model_validate(p) for p in config.provisions],
        relations=[Relation.model_validate(link) for link in links],
        services=[Competency.model_validate(s) for s in services],
    )


def get_configuration(db: Session, user: User, number: int) -> Configuration:
    return load(db, manager(db, user).institution_id, number)


class AuthorizedView(NamedTuple):
    """O que o requerente pode ver e, só para as regras, o que ficou de fora.

    ``withheld``, ``active`` e ``sources`` nunca podem chegar a uma resposta nem a um registo.
    """

    configuration: Configuration
    withheld: list[Relation]
    active: Configuration
    sources: list[PublishedProvision]


def authorized_view(db: Session, config: Configuration, access: AccessContext) -> AuthorizedView:
    """Reduz a configuração ao que o requerente pode ver."""
    # O histórico fica intacto. Uma revogação atual restringe também a consulta antiga.
    doc_ids = {p.document_id for p in config.provisions}
    # Uma fonte inativa está indisponível para todos, o que não é uma recusa de acesso.
    active = dict(
        db.execute(
            select(Document.id, access.document_filter())
            .where(
                Document.institution_id == access.institution_id,
                Document.id.in_(doc_ids),
                Document.is_active.is_(True),
            )
            .with_for_update(read=True)
        )
        .tuples()
        .all()
    )
    visible = [p for p in config.provisions if active.get(p.document_id) and access.permits(p)]
    ids = {item.id for item in visible}
    view = config.model_copy(
        update={
            "provisions": visible,
            "relations": [r for r in config.relations if r.references() <= ids],
            "services": [s for s in config.services if s.source_provision in ids],
        }
    )
    return AuthorizedView(
        view,
        [r for r in config.relations if not r.references() <= ids],
        config.model_copy(
            update={"provisions": [p for p in config.provisions if p.document_id in active]}
        ),
        config.provisions,
    )


def evaluate(db: Session, user: User, number: int, query: Inquiry) -> Assessment:
    actor = revalidate_actor(db, user_id=user.id, institution_id=user.institution_id)
    config = load(db, actor.institution_id, number)
    view, withheld, active, sources = authorized_view(
        db, config, AuthenticatedAccess(actor.institution_id, actor.role)
    )
    requested = set(query.provision_ids or [])
    if not requested <= {p.id for p in view.provisions}:
        if requested & ({p.id for p in active.provisions} - {p.id for p in view.provisions}):
            _record_refusal(db, actor)
        raise NotFoundError("Provision not found.")
    return assess(view, query, withheld, active, sources)


def _record_refusal(db: Session, actor: User) -> None:
    """POL-00: regista a decisão e o fundamento, sem identificar o recurso.

    Só há recusa quando o requerente indica uma disposição que existe, está ativa
    e lhe está vedada. A resposta continua igual à de um identificador inexistente.
    """
    db.add(
        AccessRefusal(
            institution_id=actor.institution_id,
            user_id=actor.id,
            role=actor.role,
            operation="evidence_evaluate",
            ground="source_not_authorized",
        )
    )
    db.commit()
