"""Adaptador OpenAI do estimador do diagnóstico.

Reutiliza as tentativas, o timeout, os códigos de falha e os logs do adaptador
existente. Os testes usam sempre um cliente simulado.
"""

from typing import Any

from pydantic import BaseModel

from app.decision.estimators.diagnosis import (
    AnalysisDraft,
    AnalysisInput,
    DiagnosisEstimatorIdentity,
    EvidenceDraft,
    JudgementDraft,
    JudgementInput,
    SupportInput,
)
from app.decision.estimators.diagnosis_prompts import (
    ANALYSIS_SYSTEM_PROMPT,
    DIAGNOSIS_PROMPTS_VERSION,
    JUDGEMENT_SYSTEM_PROMPT,
    SUPPORT_SYSTEM_PROMPT,
    build_analysis_prompt,
    build_judgement_prompt,
    build_support_prompt,
)
from app.decision.estimators.providers.openai import OpenAIDimensionEstimator, _response_format


class OpenAIDiagnosisEstimator:
    def __init__(self, client: Any | None = None) -> None:
        self._transport = OpenAIDimensionEstimator(client)

    @property
    def identity(self) -> DiagnosisEstimatorIdentity:
        return DiagnosisEstimatorIdentity(
            provider="openai",
            model=self._transport.identity.model,
            prompts=DIAGNOSIS_PROMPTS_VERSION,
        )

    def analyze(self, request: AnalysisInput) -> AnalysisDraft:
        return self._call(ANALYSIS_SYSTEM_PROMPT, build_analysis_prompt(request), AnalysisDraft)

    def support(self, request: SupportInput) -> EvidenceDraft:
        return self._call(SUPPORT_SYSTEM_PROMPT, build_support_prompt(request), EvidenceDraft)

    def judge(self, request: JudgementInput) -> JudgementDraft:
        return self._call(JUDGEMENT_SYSTEM_PROMPT, build_judgement_prompt(request), JudgementDraft)

    def _call[T: BaseModel](self, system: str, user: str, draft: type[T]) -> T:
        # Um ValidationError é um ValueError: o transporte trata-o como saída inválida.
        return self._transport._call(
            system,
            user,
            _response_format(draft.__name__, draft.model_json_schema()),
            draft.model_validate,
        )
