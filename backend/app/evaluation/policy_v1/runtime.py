"""Configuração de execução da avaliação v1: valores efetivos e valores planeados.

``EVALUATION_CONFIG`` declara o **plano**: tentativas e timeouts propostos, cuja
justificação continua pendente. A recolha corre com o que os adaptadores
**efetivamente** usam. O artefacto congelado ``config`` regista os dois lados,
separados, e as diferenças entre eles:

- ``effective`` — por componente (gerador de respostas, estimador, modelo B1) e
  para a recuperação. O modelo, o timeout e as tentativas configuráveis são
  lidos das mesmas ``settings`` que cada adaptador lê; o que o código do
  adaptador fixa — uma única chamada por geração e por pedido B1, e
  ``max_retries=0`` no SDK — vem das constantes abaixo. ``sources`` diz de onde
  vem cada valor. A correspondência com os adaptadores é verificada por teste,
  instanciando-os com clientes falsos;
- ``planned`` — os valores do plano, tal como estão em ``EVALUATION_CONFIG``;
- ``plan_divergences`` — cada parâmetro planeado cujo valor efetivo difere.

Nenhum valor é ajustado para coincidir com o plano. Uma recolha formal com
divergências é recusada; um ensaio de desenvolvimento regista-as no relatório.
O plano não declara parâmetros do modelo B1: os seus valores efetivos são
registados, sem comparação.

Versões
-------

- sem ``runtime_config_version`` — o formato anterior (até ``c1fdfa5``), plano e
  sem o timeout do gerador, as tentativas do gerador e do B1 nem os retries do
  SDK. Nos relatórios antigos esses valores ficam **desconhecidos**; nada os
  preenche retroativamente.
- ``policy_v1_runtime_config_2`` — o formato deste módulo.

Nenhuma chave, token ou credencial entra nesta configuração.
"""

from collections.abc import Mapping
from typing import Annotated, Any, Final, Literal

from pydantic import BaseModel, ConfigDict, Field, model_validator

from app.evaluation.policy_v1.config import EVALUATION_CONFIG

RUNTIME_CONFIG_VERSION: Final = "policy_v1_runtime_config_2"

#: Fixado no código dos adaptadores OpenAI do gerador e do modelo B1: uma única
#: chamada, sem ciclo de repetição (``answering/providers/openai.py``,
#: ``evaluation/policy_v1/baseline_openai.py``).
ADAPTER_SINGLE_CALL: Final = 1
#: ``max_retries=0`` em todos os clientes do SDK construídos pelos adaptadores.
ADAPTER_SDK_MAX_RETRIES: Final = 0

#: Parâmetros planeados e onde vivem em ``EVALUATION_CONFIG``.
PLANNED_PARAMETERS: Final = (
    ("answer_generator.timeout_seconds", ("timeouts_seconds", "generator")),
    ("answer_generator.max_attempts", ("attempts", "generator_max_attempts")),
    ("estimator.timeout_seconds", ("timeouts_seconds", "estimator")),
    ("estimator.max_attempts", ("attempts", "estimator_max_attempts")),
)

#: A origem de cada valor efetivo — para quem lê o artefacto sem o código.
SOURCES: Final[dict[str, str]] = {
    "answer_generator.provider": "settings.answer_generator_provider",
    "answer_generator.model": "settings.openai_model",
    "answer_generator.timeout_seconds": "settings.openai_timeout_seconds",
    "answer_generator.max_attempts": "adapter code: a single call",
    "answer_generator.sdk_max_retries": "adapter code: max_retries=0",
    "estimator.provider": "settings.decision_estimator_provider",
    "estimator.model": "settings.decision_estimator_model or settings.openai_model",
    "estimator.timeout_seconds": "settings.decision_estimator_timeout_seconds",
    "estimator.max_attempts": "settings.decision_estimator_max_attempts",
    "estimator.sdk_max_retries": "adapter code: max_retries=0",
    "baseline_b1.provider": "adapter code: OpenAI",
    "baseline_b1.model": "settings.decision_estimator_model or settings.openai_model",
    "baseline_b1.timeout_seconds": "settings.decision_estimator_timeout_seconds",
    "baseline_b1.max_attempts": "adapter code: a single call",
    "baseline_b1.sdk_max_retries": "adapter code: max_retries=0",
    "retrieval": "settings (top_k, context and answer limits, relevance threshold)",
}


class _Strict(BaseModel):
    model_config = ConfigDict(extra="forbid", strict=True)


class ComponentRuntime(_Strict):
    provider: str | None
    model: str | None
    timeout_seconds: int
    max_attempts: int
    sdk_max_retries: int


class RetrievalRuntime(_Strict):
    decision_retrieval_top_k: int
    answering_default_top_k: int
    answering_max_context_chars: int
    answering_max_answer_chars: int
    retrieval_min_relevance_score: Annotated[float, Field(strict=False)]


class EffectiveRuntime(_Strict):
    answer_generator: ComponentRuntime
    estimator: ComponentRuntime
    baseline_b1: ComponentRuntime
    retrieval: RetrievalRuntime


class PlanDivergence(_Strict):
    parameter: str
    planned: int
    effective: int


class RuntimeConfiguration(_Strict):
    """A configuração de execução registada por uma recolha (formato v2)."""

    runtime_config_version: Literal["policy_v1_runtime_config_2"]
    effective: EffectiveRuntime
    planned: dict[str, dict[str, int]]
    plan_divergences: list[PlanDivergence]
    sources: dict[str, str]

    @model_validator(mode="after")
    def coherent(self) -> "RuntimeConfiguration":
        # A lista registada nunca é tomada por certa: recalcula-se a partir dos
        # valores. Um digest correto não prova que ela lhes corresponde.
        recorded = [divergence.model_dump() for divergence in self.plan_divergences]
        if recorded != plan_divergences(self.effective.model_dump(), self.planned):
            raise ValueError("plan_divergences do not match the effective and planned values")
        return self


def _value(tree: Mapping[str, Any], path: str) -> Any:
    component, field = path.split(".")
    return tree[component][field]


def plan_divergences(
    effective: Mapping[str, Any], planned: Mapping[str, Mapping[str, int]]
) -> list[dict[str, Any]]:
    """Cada parâmetro planeado cujo valor efetivo difere, pela ordem do contrato."""
    missing = [
        f"{section}.{key}"
        for _, (section, key) in PLANNED_PARAMETERS
        if key not in planned.get(section, {})
    ]
    if missing:
        raise ValueError(f"planned values are missing: {', '.join(missing)}")
    return [
        {
            "parameter": parameter,
            "planned": planned[section][key],
            "effective": _value(effective, parameter),
        }
        for parameter, (section, key) in PLANNED_PARAMETERS
        if planned[section][key] != _value(effective, parameter)
    ]


def planned_values(config: Mapping[str, Any]) -> dict[str, dict[str, int]]:
    """Os valores do plano, tal como estão na configuração da avaliação."""
    return {
        "attempts": dict(config["attempts"]),
        "timeouts_seconds": dict(config["timeouts_seconds"]),
    }


def _effective() -> dict[str, Any]:
    # Lido só aqui: o resto da avaliação — e a reanálise offline — não depende
    # da configuração operacional.
    from app.core.config import settings

    estimator_model = settings.decision_estimator_model or settings.openai_model
    return {
        "answer_generator": {
            "provider": settings.answer_generator_provider,
            "model": settings.openai_model,
            "timeout_seconds": settings.openai_timeout_seconds,
            "max_attempts": ADAPTER_SINGLE_CALL,
            "sdk_max_retries": ADAPTER_SDK_MAX_RETRIES,
        },
        "estimator": {
            "provider": settings.decision_estimator_provider,
            "model": estimator_model,
            "timeout_seconds": settings.decision_estimator_timeout_seconds,
            "max_attempts": settings.decision_estimator_max_attempts,
            "sdk_max_retries": ADAPTER_SDK_MAX_RETRIES,
        },
        "baseline_b1": {
            "provider": "openai",
            "model": estimator_model,
            "timeout_seconds": settings.decision_estimator_timeout_seconds,
            "max_attempts": ADAPTER_SINGLE_CALL,
            "sdk_max_retries": ADAPTER_SDK_MAX_RETRIES,
        },
        "retrieval": {
            "decision_retrieval_top_k": settings.decision_retrieval_top_k,
            "answering_default_top_k": settings.answering_default_top_k,
            "answering_max_context_chars": settings.answering_max_context_chars,
            "answering_max_answer_chars": settings.answering_max_answer_chars,
            "retrieval_min_relevance_score": settings.retrieval_min_relevance_score,
        },
    }


def runtime_payload() -> dict[str, Any]:
    """A configuração de execução efetiva, o plano e as divergências."""
    effective = _effective()
    planned = planned_values(EVALUATION_CONFIG)
    payload = {
        "runtime_config_version": RUNTIME_CONFIG_VERSION,
        "effective": effective,
        "planned": planned,
        "plan_divergences": plan_divergences(effective, planned),
        "sources": dict(SOURCES),
    }
    # O contrato garante a forma antes de entrar no artefacto congelado.
    return RuntimeConfiguration.model_validate(payload).model_dump(mode="json")
