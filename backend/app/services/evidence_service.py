"""Publicação atómica e leitura da evidência por instituição e versão."""

from sqlalchemy import func, select
from sqlalchemy.orm import Session

from app.core.exceptions import ConflictError, NotFoundError, ValidationError
from app.models.document import Document
from app.models.document_version import DocumentVersion
from app.models.evidence import EvidenceConfiguration, Provision, ProvisionRelation, ServiceCatalog
from app.models.user import User
from app.schemas.evidence import (
    Assessment,
    Competency,
    Configuration,
    Inquiry,
    Instrument,
    ProvisionRead,
    Publication,
    PublishedProvision,
    Relation,
    Version,
)
from app.services.authorization_service import revalidate_actor
from app.services.evidence_rules import assess
from app.services.provision_service import manager


def _snapshot(db: Session, actor: User, data: Publication) -> list[PublishedProvision]:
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
        snapshot.append(
            PublishedProvision(
                **ProvisionRead.model_validate(item).model_dump(),
                title=doc.title,
                instrument=Instrument.model_validate(doc),
                access_roles=doc.access_roles,
                version_number=version.version_number,
                checksum_sha256=version.checksum_sha256,
            )
        )
    return snapshot


def publish(db: Session, user: User, data: Publication) -> Version:
    # O lock exclusivo da instituição serializa a numeração e a revisão concorrente.
    actor = manager(db, user, writing=True)
    items = _snapshot(db, actor, data)
    previous = db.scalar(
        select(func.max(EvidenceConfiguration.version)).where(
            EvidenceConfiguration.institution_id == actor.institution_id
        )
    )
    config = EvidenceConfiguration(
        institution_id=actor.institution_id,
        version=(previous or 0) + 1,
        published_by=actor.id,
        provisions=[p.model_dump(mode="json") for p in items],
        material_facts=data.material_facts,
        max_alternatives=data.max_alternatives,
    )
    db.add(config)
    db.flush()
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


def _load(db: Session, actor: User, number: int) -> Configuration:
    config = db.scalar(
        select(EvidenceConfiguration).where(
            EvidenceConfiguration.institution_id == actor.institution_id,
            EvidenceConfiguration.version == number,
        )
    )
    if not config:
        raise NotFoundError("Evidence configuration not found.")
    links = db.scalars(
        select(ProvisionRelation)
        .where(
            ProvisionRelation.institution_id == actor.institution_id,
            ProvisionRelation.configuration_id == config.id,
        )
        .order_by(ProvisionRelation.id)
    )
    services = db.scalars(
        select(ServiceCatalog)
        .where(
            ServiceCatalog.institution_id == actor.institution_id,
            ServiceCatalog.configuration_id == config.id,
        )
        .order_by(ServiceCatalog.service_id, ServiceCatalog.intervention_kind, ServiceCatalog.id)
    )
    return Configuration(
        **Version.model_validate(config).model_dump(),
        material_facts=config.material_facts,
        max_alternatives=config.max_alternatives,
        provisions=[PublishedProvision.model_validate(p) for p in config.provisions],
        relations=[Relation.model_validate(link) for link in links],
        services=[Competency.model_validate(s) for s in services],
    )


def get_configuration(db: Session, user: User, number: int) -> Configuration:
    return _load(db, manager(db, user), number)


def evaluate(db: Session, user: User, number: int, query: Inquiry) -> Assessment:
    actor = revalidate_actor(db, user_id=user.id, institution_id=user.institution_id)
    config = _load(db, actor, number)
    # O histórico fica intacto. Uma revogação atual restringe também a consulta antiga.
    doc_ids = {p.document_id for p in config.provisions}
    allowed = set(
        db.scalars(
            select(Document.id)
            .where(
                Document.institution_id == actor.institution_id,
                Document.id.in_(doc_ids),
                Document.is_active.is_(True),
                (func.cardinality(Document.access_roles) == 0)
                | Document.access_roles.contains([actor.role]),
            )
            .with_for_update(read=True)
        )
    )
    visible = [
        p
        for p in config.provisions
        if p.document_id in allowed and (not p.access_roles or actor.role in p.access_roles)
    ]
    ids = {item.id for item in visible}
    if query.provision_ids and not set(query.provision_ids) <= ids:
        raise NotFoundError("Provision not found.")
    config.provisions = visible
    config.relations = [r for r in config.relations if r.references() <= ids]
    config.services = [s for s in config.services if s.source_provision in ids]
    return assess(config, query)
