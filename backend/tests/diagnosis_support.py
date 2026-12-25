"""Estimador simulado, publicação e chamada ao serviço, para os testes do diagnóstico.

Instituições, documentos, serviços e registos são fictícios. O estimador só
reconhece fontes pelo texto que recebeu: se uma não lhe chegar, o teste falha.
"""

from collections.abc import Callable
from typing import Any
from uuid import UUID

from fastapi.testclient import TestClient
from sqlalchemy.orm import Session, sessionmaker

from app.decision.estimators.diagnosis import (
    AnalysisDraft,
    AnalysisInput,
    DiagnosisEstimatorIdentity,
    EvidenceDraft,
    JudgementDraft,
    JudgementInput,
    SupportInput,
)
from app.models.user import User
from app.schemas.diagnosis import CompletedDiagnosis, DiagnosisOutcome, DiagnosisRequest
from app.services.diagnosis_service import diagnose_authenticated, diagnose_public
from tests.test_evidence_api import CONFIG

PHASES = ["1", "2", "3", "4"]
MATTER = "matricula"


def fact(code: str, options: list[str] | None = None, supply: str = "yes") -> dict:
    return {
        "code": code,
        "label": f"Facto {code}",
        "options": options or [],
        "safe_supply": supply,
    }


def procedure(*facts: dict, code: str = "matricula", matters: list[str] | None = None) -> dict:
    return {
        "code": code,
        "label": "Procedimento fictício",
        "domain": "dominio_ficticio",
        "matters": matters or [MATTER],
        "facts": list(facts),
    }


def service(source: str | None, code: str, kind: str = "act", **fields: Any) -> dict:
    return {
        "service_id": code,
        "name": f"Serviço {code}",
        "email": f"{code.replace('_', '-')}@example.org",
        "intervention_kind": kind,
        "scope": {},
        "matter": MATTER,
        "status": "documented",
        "source_provision": source,
    } | fields


def publish(
    client: TestClient,
    manager: dict[str, str],
    ids: list[str],
    *,
    procedures: list[dict] | None = None,
    subjects: list[dict] | None = None,
    services: list[dict] | None = None,
    relations: list[dict] | None = None,
) -> dict:
    procedures = [procedure(fact("phase", PHASES))] if procedures is None else procedures
    facts = {f["code"] for p in procedures for f in p["facts"]}
    response = client.post(
        CONFIG,
        headers=manager,
        json={
            "provision_ids": ids,
            "relations": relations or [],
            "services": services or [],
            "material_facts": sorted(facts),
            "procedures": procedures,
            "restricted_subjects": subjects or [],
        },
    )
    assert response.status_code == 201, response.text
    return response.json()


def claim(name: str = "c1", **fields: Any) -> dict:
    return {
        "id": name,
        "text": f"Afirmação {name}",
        "core": True,
        "interpretation": None,
        "requires_record": False,
    } | fields


def analysis(*claims: dict, search: str = "matrícula", **fields: Any) -> AnalysisDraft:
    return AnalysisDraft.model_validate(
        {
            "scope": "within",
            "procedure": "matricula",
            "matter": MATTER,
            "facts": [],
            "interpretations": [{"id": "i1", "label": "Leitura", "search_query": search}],
            "claims": list(claims) or [claim()],
            "restricted_subjects": [],
        }
        | fields
    )


def states(name: str, *supports: tuple, claim: str = "c1") -> dict:
    """Proposição sustentada por ``(excerto da fonte, extensão, condições)``."""
    return {"id": name, "claim": claim, "supports": supports}


def evidence(
    *propositions: dict,
    incompatible: list[tuple[str, str]] | None = None,
    depends: dict[str, list[str]] | None = None,
) -> Callable[[SupportInput], EvidenceDraft]:
    def build(request: SupportInput) -> EvidenceDraft:
        def source(excerpt: str) -> str:
            matches = [s.id for s in request.sources if excerpt in s.text]
            assert len(matches) == 1, (excerpt, [s.text for s in request.sources])
            return matches[0]

        return EvidenceDraft.model_validate(
            {
                "propositions": [
                    {"id": p["id"], "claim": p["claim"], "text": f"Conteúdo {p['id']}"}
                    for p in propositions
                ],
                "supports": [
                    {
                        "proposition": p["id"],
                        "source": source(excerpt),
                        "extent": extent,
                        "conditions": [
                            {"fact": k, "values": v}
                            for k, v in (conditions[0] if conditions else {}).items()
                        ],
                    }
                    for p in propositions
                    for excerpt, extent, *conditions in p["supports"]
                ],
                "dependencies": [
                    {"claim": k, "facts": v} for k, v in (depends or {}).items()
                ],
                "incompatible": [{"first": a, "second": b} for a, b in incompatible or []],
            }
        )

    return build


def judgement(
    *kinds: str, removed: str = "no", useful: str = "yes", safe: str = "yes"
) -> Callable[[JudgementInput], JudgementDraft]:
    def build(request: JudgementInput) -> JudgementDraft:
        return JudgementDraft.model_validate(
            {
                "interventions": list(kinds),
                "needs": [{"fact": q.code, "removed": removed} for q in request.questions],
                "forms": [
                    {
                        "id": f.id,
                        "usefulness": useful,
                        "safety": safe,
                        "recognizability": "yes" if f.kind == "alternatives" else None,
                        "gap": "O que fica por esclarecer.",
                    }
                    for f in request.forms
                ],
            }
        )

    return build


class ScriptedEstimator:
    """Devolve o que o teste indica e guarda tudo o que recebeu."""

    def __init__(
        self,
        analyze: Any = None,
        support: Any = None,
        judge: Any = None,
        before: Callable[[str], None] | None = None,
    ) -> None:
        self._steps = {
            "analysis": analyze or analysis(),
            "support": support or evidence(),
            "judgement": judge or judgement(),
        }
        self._before = before
        self.received: list[Any] = []

    @property
    def identity(self) -> DiagnosisEstimatorIdentity:
        return DiagnosisEstimatorIdentity("scripted", "modelo-simulado", "prompts-simulados")

    def _run(self, stage: str, request: Any) -> Any:
        self.received.append(request)
        if self._before:
            self._before(stage)
        step = self._steps[stage]
        if isinstance(step, Exception):
            raise step
        return step(request) if callable(step) else step

    def analyze(self, request: AnalysisInput) -> AnalysisDraft:
        return self._run("analysis", request)

    def support(self, request: SupportInput) -> EvidenceDraft:
        return self._run("support", request)

    def judge(self, request: JudgementInput) -> JudgementDraft:
        return self._run("judgement", request)


def outcome(
    factory: sessionmaker[Session],
    requester: str | dict[str, str],
    text: str,
    estimator: ScriptedEstimator,
    **fields: Any,
) -> DiagnosisOutcome:
    """``requester``: identificador da conta ou cabeçalho da sessão pública."""
    request = DiagnosisRequest(text=text, language="pt", **fields)
    with factory() as db:
        if isinstance(requester, dict):
            return diagnose_public(db, requester.get("X-Public-Session"), request, estimator)
        user = db.get(User, UUID(requester))
        assert user
        return diagnose_authenticated(db, user, request, estimator)


def completed(*args: Any, **fields: Any) -> CompletedDiagnosis:
    result = outcome(*args, **fields)
    assert isinstance(result, CompletedDiagnosis), result
    return result
