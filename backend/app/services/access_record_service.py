"""Recusas efetivas de autorização num pedido de diagnóstico.

Só três situações são recusas: o pedido refere diretamente uma disposição que
existe e está vedada, pede um assunto que a instituição reserva a outros papéis,
ou depende de um registo que a fonte institucional recusou. Uma pesquisa vazia,
uma fonte inativa ou uma competência não documentada nunca o são.
"""

import logging
from uuid import UUID

from sqlalchemy.orm import Session

from app.decision.estimators.diagnosis import AnalysisDraft
from app.institutional.contracts import InstitutionalAccessOutcome
from app.models.public_access import AccessRefusal
from app.schemas.diagnosis import DiagnosisRequest, Refusal
from app.services.access_context import AccessContext, AuthenticatedAccess
from app.services.evidence_service import AuthorizedView

logger = logging.getLogger(__name__)


def refusals(
    access: AccessContext,
    view: AuthorizedView,
    request: DiagnosisRequest,
    analysis: AnalysisDraft,
) -> list[Refusal]:
    found = []
    visible = {p.id for p in view.configuration.provisions}
    withheld = {p.id for p in view.active.provisions} - visible
    if withheld & set(request.provision_ids):
        found.append(
            Refusal(ground="explicit_reference", claims=[c.id for c in analysis.claims])
        )
    role = access.role if isinstance(access, AuthenticatedAccess) else None
    roles = {s.code: s.roles for s in view.configuration.restricted_subjects}
    found += [
        Refusal(ground="restricted_subject", subject=s.code, claims=s.claims)
        for s in analysis.restricted_subjects
        if role not in roles[s.code]
    ]
    individual = [c.id for c in analysis.claims if c.requires_record]
    if request.institutional_access is InstitutionalAccessOutcome.ACCESS_DENIED and individual:
        found.append(Refusal(ground="institutional_source", claims=individual))
    return found


def record(
    db: Session, access: AccessContext, user_id: UUID | None, found: list[Refusal]
) -> None:
    """Guarda o fundamento, sem o recurso. O público fica só no log da aplicação."""
    for refusal in found:
        if isinstance(access, AuthenticatedAccess) and user_id is not None:
            db.add(
                AccessRefusal(
                    institution_id=access.institution_id,
                    user_id=user_id,
                    role=access.role,
                    operation="diagnosis",
                    ground=refusal.ground,
                )
            )
        else:
            logger.warning("Diagnosis access refused: ground=%s", refusal.ground)
