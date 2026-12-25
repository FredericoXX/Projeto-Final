"""Pesquisa por disposição na última configuração publicada.

A ordem é fixa: autorizar, pesquisar só o que foi autorizado, juntar as
disposições visíveis que substituem ou alteram as encontradas e assinalar a
vigência de cada uma. Uma disposição fora de vigor é devolvida com o motivo.
"""

import logging
from datetime import date
from uuid import UUID

from sqlalchemy import select
from sqlalchemy.orm import Session

from app.core.exceptions import ServiceUnavailableError, ValidationError
from app.core.language import resolve_language
from app.core.text_normalization import normalize_text
from app.core.timezone import local_date
from app.models.evidence import EvidenceConfiguration, ProvisionFragment
from app.models.institution import Institution
from app.models.user import User
from app.retrieval.base import RetrievalContext, RetrievalQuery
from app.retrieval.lexical import CANDIDATE_MAX
from app.retrieval.provisions import ProvisionLexicalRetriever
from app.schemas.evidence import (
    AccountProvisionSearch,
    Inquiry,
    ProvisionResult,
    ProvisionSearch,
    ProvisionSearchResult,
    Relation,
    Scope,
)
from app.services import evidence_service, public_session_service
from app.services.access_context import AccessContext, AuthenticatedAccess
from app.services.authorization_service import revalidate_actor
from app.services.evidence_rules import assess
from app.services.evidence_service import AuthorizedView
from app.services.institution_service import get_institution

logger = logging.getLogger(__name__)

NOT_SEARCHABLE_MESSAGE = "Provision search is not available for this institution yet."


def search_authenticated(
    db: Session, user: User, payload: AccountProvisionSearch
) -> ProvisionSearchResult:
    actor = revalidate_actor(db, user_id=user.id, institution_id=user.institution_id)
    institution = get_institution(db, actor.institution_id)
    access = AuthenticatedAccess(institution.id, actor.role)
    return _search(db, institution, access, payload, payload.reference_date)


def search_public(
    db: Session, token: str | None, payload: ProvisionSearch
) -> ProvisionSearchResult:
    institution, access = public_session_service.resolve(db, token)
    return _search(db, institution, access, payload, None)


def searchable_configuration(db: Session, institution_id: UUID) -> EvidenceConfiguration:
    """Última versão, com fragmentos. Nunca recua para uma versão anterior.

    Uma configuração sem fragmentos não equivale a uma pesquisa sem resultados:
    quem chama tem de distinguir a falta de evidência da falta de índice.
    """
    config = db.scalar(
        select(EvidenceConfiguration)
        .where(EvidenceConfiguration.institution_id == institution_id)
        .order_by(EvidenceConfiguration.version.desc())
        .limit(1)
    )
    if config is None or not db.scalar(
        select(ProvisionFragment.id)
        .where(
            ProvisionFragment.configuration_id == config.id,
            ProvisionFragment.institution_id == institution_id,
        )
        .limit(1)
    ):
        logger.warning(
            "Provision search unavailable: ground=%s institution=%s",
            "configuration_not_indexed" if config else "no_configuration",
            institution_id,
        )
        raise ServiceUnavailableError(NOT_SEARCHABLE_MESSAGE)
    return config


def _with_successors(matched: list[UUID], relations: list[Relation]) -> list[UUID]:
    """Acrescenta, em cadeia, o que substitui ou altera cada disposição."""
    selected = list(matched)
    for current in selected:  # a lista cresce durante a iteração, sem repetições
        for link in relations:
            if (
                link.relation_type in ("replaces", "amends")
                and link.to_provision == current
                and link.from_provision not in selected
            ):
                selected.append(link.from_provision)
    return selected


def _search(
    db: Session,
    institution: Institution,
    access: AccessContext,
    payload: ProvisionSearch,
    requested_date: date | None,
) -> ProvisionSearchResult:
    language = resolve_language(
        payload.language,
        supported_languages=institution.supported_languages,
        fallback=institution.default_language,
    )
    if not normalize_text(payload.query):
        raise ValidationError("query must contain searchable text")
    reference_date = requested_date or local_date(institution.timezone)
    config = searchable_configuration(db, institution.id)
    return search_view(
        db,
        evidence_service.authorized_view(
            db, evidence_service.load(db, institution.id, config.version), access
        ),
        configuration_id=config.id,
        institution_id=institution.id,
        query=payload.query,
        language=language,
        reference_date=reference_date,
        facts=payload.facts,
        top_k=payload.top_k,
    )


def search_view(
    db: Session,
    authorized: AuthorizedView,
    *,
    configuration_id: UUID,
    institution_id: UUID,
    query: str,
    language: str,
    reference_date: date,
    facts: Scope,
    top_k: int,
    same_case: bool = False,
) -> ProvisionSearchResult:
    """Pesquisa numa configuração já reduzida ao que o requerente pode ver.

    Com ``same_case``, o que os factos conhecidos situam noutro caso não ocupa
    lugares em ``top_k``.
    """
    view, withheld, _, sources = authorized
    result = ProvisionSearchResult(
        configuration_version=view.version,
        reference_date=reference_date,
        language=language,
        results=[],
        relations=[],
    )
    scores: dict[UUID, float] = {}
    if view.provisions:
        found = ProvisionLexicalRetriever(configuration_id, [p.id for p in view.provisions]).search(
            db,
            RetrievalQuery.from_text(query),
            RetrievalContext(
                institution_id=institution_id, language=language, reference_date=reference_date
            ),
            # O corte por top_k aplica-se às disposições e não aos seus fragmentos.
            CANDIDATE_MAX,
            False,
        )
        owners = dict(
            db.execute(
                select(ProvisionFragment.id, ProvisionFragment.provision_id).where(
                    ProvisionFragment.id.in_([e.chunk_id for e in found.evidence])
                )
            )
            .tuples()
            .all()
        )
        for evidence in found.evidence:
            # Os resultados chegam ordenados: o primeiro fragmento é o melhor.
            scores.setdefault(owners[evidence.chunk_id], evidence.score)
    if same_case:
        scopes = {p.id: p.scope for p in view.provisions}
        scores = {
            key: score
            for key, score in scores.items()
            if all(facts.get(name, value) == value for name, value in scopes[key].items())
        }
    matched = list(scores)[:top_k]
    if not matched:
        return result
    selected = _with_successors(matched, view.relations)
    report = assess(
        view,
        Inquiry(reference_date=reference_date, facts=facts, provision_ids=selected),
        withheld,
        sources=sources,
    )
    items = {p.id: p for p in report.provisions}
    result.results = [
        ProvisionResult(
            origin="match" if key in matched else "related",
            score=scores[key] if key in matched else None,
            provision=items[key],
            validity=report.validity[key],
        )
        for key in selected
    ]
    result.relations = report.relations
    return result
