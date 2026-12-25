"""Configuração de execução efetiva congelada: timeout do gerador, tentativas e
retries, separados do plano.

Fixtures técnicas e sintéticas; nenhum fornecedor é chamado — os adaptadores
recebem clientes falsos que registam os parâmetros e falham.
"""

import copy
import json
from collections.abc import Callable
from datetime import date
from pathlib import Path
from typing import Any

import pytest
from fastapi.testclient import TestClient
from sqlalchemy.orm import Session, sessionmaker

from app.core.config import settings
from app.evaluation.policy_v1.artifacts import artifact_digests, config_payload
from app.evaluation.policy_v1.config import EVALUATION_CONFIG
from app.evaluation.policy_v1.freeze import canonical_bytes, sha256
from tests.policy_v1_offline_support import (
    COMMIT,
    SyntheticCollection,
    build_collection,
    run_offline,
    score_argv,
    with_previous_runtime,
)


@pytest.fixture
def planned_settings(monkeypatch: pytest.MonkeyPatch) -> pytest.MonkeyPatch:
    """Settings iguais ao plano, independentemente do ``.env`` da máquina."""
    monkeypatch.setattr(settings, "openai_timeout_seconds", 30)
    monkeypatch.setattr(settings, "decision_estimator_timeout_seconds", 30)
    monkeypatch.setattr(settings, "decision_estimator_max_attempts", 1)
    monkeypatch.setattr(settings, "openai_model", "synthetic-model")
    monkeypatch.setattr(settings, "decision_estimator_model", None)
    return monkeypatch


def _runtime() -> dict[str, Any]:
    runtime: dict[str, Any] = config_payload()["runtime"]
    return runtime


# --- O timeout efetivo do gerador entra no artefacto congelado ---------------------------


def test_the_generator_timeout_changes_the_config_digest(
    planned_settings: pytest.MonkeyPatch,
) -> None:
    before = artifact_digests(("config",))["config"]
    assert _runtime()["plan_divergences"] == []

    planned_settings.setattr(settings, "openai_timeout_seconds", 91)

    assert artifact_digests(("config",))["config"] != before
    runtime = _runtime()
    assert runtime["effective"]["answer_generator"]["timeout_seconds"] == 91
    assert runtime["plan_divergences"] == [
        {"parameter": "answer_generator.timeout_seconds", "planned": 30, "effective": 91}
    ]


def test_planned_and_effective_values_are_kept_apart(planned_settings: pytest.MonkeyPatch) -> None:
    planned_settings.setattr(settings, "decision_estimator_timeout_seconds", 45)
    planned_settings.setattr(settings, "decision_estimator_max_attempts", 2)

    runtime = _runtime()

    # O plano fica como está; os valores efetivos não são ajustados a ele.
    assert runtime["planned"] == {
        "attempts": EVALUATION_CONFIG["attempts"],
        "timeouts_seconds": EVALUATION_CONFIG["timeouts_seconds"],
    }
    assert runtime["effective"]["estimator"]["timeout_seconds"] == 45
    assert runtime["effective"]["estimator"]["max_attempts"] == 2
    assert {d["parameter"] for d in runtime["plan_divergences"]} == {
        "estimator.timeout_seconds",
        "estimator.max_attempts",
    }
    # O modelo B1 não tem valores no plano: registado, sem comparação.
    assert runtime["effective"]["baseline_b1"]["timeout_seconds"] == 45
    assert runtime["sources"]["answer_generator.timeout_seconds"] == (
        "settings.openai_timeout_seconds"
    )
    assert "key" not in json.dumps(runtime).lower()


# --- Os valores declarados são os que os adaptadores usam ---------------------------------


class _RecordingClient:
    """Cliente falso do SDK: regista a construção e as chamadas, e falha."""

    built: list[dict[str, Any]] = []
    calls: list[dict[str, Any]] = []

    def __init__(self, **kwargs: Any) -> None:
        type(self).built.append(kwargs)
        self.chat = self
        self.completions = self

    def create(self, **kwargs: Any) -> Any:
        type(self).calls.append(kwargs)
        raise ValueError("synthetic failure")


@pytest.fixture
def recording_client(planned_settings: pytest.MonkeyPatch) -> type[_RecordingClient]:
    import openai

    _RecordingClient.built = []
    _RecordingClient.calls = []
    planned_settings.setattr(openai, "OpenAI", _RecordingClient)
    planned_settings.setattr(settings, "openai_api_key", "synthetic-test-key")
    return _RecordingClient


def test_the_answer_generator_uses_the_recorded_values(
    recording_client: type[_RecordingClient], planned_settings: pytest.MonkeyPatch
) -> None:
    from app.answering.base import AnswerGenerationError, AnsweringContext
    from app.answering.providers.openai import OpenAIAnswerGenerator

    planned_settings.setattr(settings, "openai_timeout_seconds", 77)
    recorded = _runtime()["effective"]["answer_generator"]

    with pytest.raises(AnswerGenerationError):
        OpenAIAnswerGenerator().generate(
            AnsweringContext(
                query="q", language="pt", institution_name="", evidence=(), max_context_chars=10
            )
        )

    assert recording_client.built == [
        {
            "api_key": "synthetic-test-key",
            "timeout": recorded["timeout_seconds"],
            "max_retries": recorded["sdk_max_retries"],
        }
    ]
    assert len(recording_client.calls) == recorded["max_attempts"]
    assert recording_client.calls[0]["model"] == recorded["model"]


def test_the_estimator_uses_the_recorded_values(
    recording_client: type[_RecordingClient], planned_settings: pytest.MonkeyPatch
) -> None:
    from app.decision.estimators.base import AnalysisRequest, EstimationError
    from app.decision.estimators.providers.openai import OpenAIDimensionEstimator

    planned_settings.setattr(settings, "decision_estimator_timeout_seconds", 44)
    planned_settings.setattr(settings, "decision_estimator_max_attempts", 2)
    recorded = _runtime()["effective"]["estimator"]

    with pytest.raises(EstimationError):
        OpenAIDimensionEstimator().analyze(
            AnalysisRequest(
                query="q",
                language="pt",
                reference_date=date(2026, 10, 1),
                requester_role="student",
                scope_description="Atendimento académico sintético.",
                topics=(),
            )
        )

    assert recording_client.built[0]["timeout"] == recorded["timeout_seconds"]
    assert recording_client.built[0]["max_retries"] == recorded["sdk_max_retries"]
    assert len(recording_client.calls) == recorded["max_attempts"] == 2
    assert {call["model"] for call in recording_client.calls} == {recorded["model"]}


def test_the_b1_model_uses_the_recorded_values(
    recording_client: type[_RecordingClient], planned_settings: pytest.MonkeyPatch
) -> None:
    from app.decision.estimators.base import EstimationError
    from app.evaluation.policy_v1.baseline_openai import OpenAIBaselineModel

    planned_settings.setattr(settings, "decision_estimator_timeout_seconds", 33)
    recorded = _runtime()["effective"]["baseline_b1"]

    with pytest.raises(EstimationError):
        OpenAIBaselineModel().respond("system", "user")

    assert recording_client.built[0]["timeout"] == recorded["timeout_seconds"]
    assert recording_client.built[0]["max_retries"] == recorded["sdk_max_retries"]
    assert len(recording_client.calls) == recorded["max_attempts"]
    assert recording_client.calls[0]["model"] == recorded["model"]


# --- Recolha e reanálise -----------------------------------------------------------------


def test_a_formal_collection_with_plan_divergences_is_refused_before_any_case(
    client: TestClient,
    test_session_factory: sessionmaker[Session],
    tmp_path: Path,
    policy_v1_executor: Any,
    planned_settings: pytest.MonkeyPatch,
) -> None:
    from scripts.run_policy_v1_evaluation import EXIT_REFUSED
    from tests.decision_support import DEFAULT_CATALOG
    from tests.test_policy_v1_audit_round2 import _executor_inputs

    main, calls = policy_v1_executor
    # Congelado com o mesmo valor: o artefacto coincide, mas difere do plano.
    planned_settings.setattr(settings, "openai_timeout_seconds", 91)
    argv = _executor_inputs(
        client, test_session_factory, tmp_path, frozen_catalog={"version": 1, **DEFAULT_CATALOG}
    )

    assert main([*argv, "--formal"]) == EXIT_REFUSED
    assert calls == []
    assert not (tmp_path / "report.json").exists()


def test_a_collection_records_the_effective_runtime_and_the_rescoring_keeps_it(
    client: TestClient,
    test_session_factory: sessionmaker[Session],
    tmp_path: Path,
    planned_settings: pytest.MonkeyPatch,
    capsys: pytest.CaptureFixture[str],
) -> None:
    from app.evaluation.policy_v1 import baseline_openai
    from app.evaluation.policy_v1.conditions import BaselineResponse
    from scripts import run_policy_v1_evaluation as module
    from tests.decision_support import (
        DEFAULT_CATALOG,
        RecordingGenerator,
        ScriptedEstimator,
        analysis,
        support_by_title,
    )
    from tests.test_policy_v1_audit_round2 import _executor_inputs
    from tests.test_policy_v1_evaluation import _Baseline
    from tests.test_policy_v1_evaluation_audit import COMMIT

    planned_settings.setattr(settings, "openai_timeout_seconds", 45)
    argv = _executor_inputs(
        client, test_session_factory, tmp_path, frozen_catalog={"version": 1, **DEFAULT_CATALOG}
    )
    estimator = ScriptedEstimator(
        result=analysis(), assess_with=support_by_title({"I1": "regulation"})
    )
    baseline = _Baseline(BaselineResponse("answer", "Resposta sintética do B1.", ("E1",), None))
    planned_settings.setattr(module, "SessionLocal", test_session_factory)
    planned_settings.setattr(module, "git_state", lambda repository: (COMMIT, True))
    planned_settings.setattr(module, "get_dimension_estimator", lambda: estimator)
    planned_settings.setattr(module, "get_answer_generator", RecordingGenerator)
    planned_settings.setattr(baseline_openai, "OpenAIBaselineModel", lambda: baseline)

    assert module.main(argv) == 0
    assert "answer_generator.timeout_seconds" in capsys.readouterr().err

    report = json.loads((tmp_path / "report.json").read_text(encoding="utf-8"))
    effective = report["runtime"]["effective"]["answer_generator"]
    assert effective["timeout_seconds"] == 45
    assert report["runtime"]["plan_divergences"][0]["effective"] == 45
    assert report["versions"]["runtime_config"] == "policy_v1_runtime_config_2"

    # A reanálise lê o valor registado, sem configuração operacional nem base.
    completed = run_offline(
        [
            "--report",
            str(tmp_path / "report.json"),
            "--cases",
            str(tmp_path / "cases.json"),
            "--adjudication",
            str(tmp_path / "adjudication.json"),
            "--freeze-manifest",
            str(tmp_path / "freeze-manifest.json"),
            "--output",
            str(tmp_path / "analysis.json"),
        ]
    )
    assert completed.returncode == 0, completed.stderr
    runtime = json.loads((tmp_path / "analysis.json").read_text(encoding="utf-8"))[
        "collection_runtime"
    ]
    assert runtime["status"] == "recorded"
    assert runtime["effective"]["answer_generator"]["timeout_seconds"] == 45
    assert runtime["plan_divergences"][0]["parameter"] == "answer_generator.timeout_seconds"


@pytest.fixture(scope="module")
def formal() -> SyntheticCollection:
    return build_collection(set_id="policy-v1-test", mode="formal", traced=True)


def test_a_previous_runtime_format_is_never_formal(
    formal: SyntheticCollection,
    tmp_path: Path,
    monkeypatch: pytest.MonkeyPatch,
    capsys: pytest.CaptureFixture[str],
) -> None:
    from scripts import score_policy_v1_report as module

    monkeypatch.setattr(module, "git_state", lambda repository: ("b" * 40, True))
    paths = with_previous_runtime(formal).write(tmp_path)

    assert module.main(score_argv(paths, tmp_path / "f.json", inventory=True, formal=True)) == 6
    assert "effective runtime configuration" in capsys.readouterr().err
    assert not (tmp_path / "f.json").exists()


def test_a_previous_runtime_is_reported_without_backfilling(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    from scripts import score_policy_v1_report as module

    monkeypatch.setattr(module, "git_state", lambda repository: ("b" * 40, True))
    paths = with_previous_runtime(build_collection()).write(tmp_path)

    assert module.main(score_argv(paths, tmp_path / "a.json")) == 0
    analysis = json.loads((tmp_path / "a.json").read_text(encoding="utf-8"))
    runtime = analysis["collection_runtime"]
    assert runtime["status"] == "previous_format"
    assert "answer_generator.timeout_seconds" in runtime["not_recorded"]
    assert "effective" not in runtime
    assert "effective_runtime_configuration" in analysis["verification"]["unverifiable"]
    assert analysis["verification"]["checks"]["runtime_plan_divergences"] == "not_recorded"


# --- As divergências registadas têm de corresponder aos valores --------------------------


def _with_runtime(
    collection: SyntheticCollection, change: Callable[[dict[str, Any]], None]
) -> SyntheticCollection:
    """Altera a configuração registada e recalcula todos os digests que a cobrem.

    Assim só a coerência interna distingue o relatório: a proveniência por digest
    continua a coincidir.
    """
    copied = copy.deepcopy(collection)
    change(copied.report["runtime"])
    data = canonical_bytes(
        {"evaluation": copied.report["config"], "runtime": copied.report["runtime"]}
    )
    copied.report["code_artifact_digests"]["config"] = sha256(data)
    copied.manifest["artifacts"]["config"].update(sha256=sha256(data), bytes=len(data))
    copied.report["inputs"]["freeze_manifest"] = {
        "file_sha256": sha256(json.dumps(copied.manifest).encode()),
        "frozen_sha256": sha256(canonical_bytes(copied.manifest)),
        "code_commit": COMMIT,
    }
    return copied


def _omitted(runtime: dict[str, Any]) -> None:
    runtime["effective"]["answer_generator"]["timeout_seconds"] = 91
    runtime["plan_divergences"] = []


def _invented(runtime: dict[str, Any]) -> None:
    runtime["plan_divergences"] = [
        {"parameter": "estimator.max_attempts", "planned": 1, "effective": 9}
    ]


def _incomplete_plan(runtime: dict[str, Any]) -> None:
    del runtime["planned"]["attempts"]["estimator_max_attempts"]


def _rewritten_plan(runtime: dict[str, Any]) -> None:
    runtime["effective"]["answer_generator"]["timeout_seconds"] = 91
    runtime["planned"]["timeouts_seconds"]["generator"] = 91
    runtime["plan_divergences"] = []


@pytest.mark.parametrize(
    ("change", "code", "message"),
    [
        (_omitted, 3, "plan_divergences do not match"),
        (_invented, 3, "plan_divergences do not match"),
        (_incomplete_plan, 3, "planned values are missing"),
        (_rewritten_plan, 5, "the recorded plan differs"),
    ],
)
def test_an_incoherent_runtime_is_refused_even_with_matching_digests(
    tmp_path: Path,
    monkeypatch: pytest.MonkeyPatch,
    capsys: pytest.CaptureFixture[str],
    change: Callable[[dict[str, Any]], None],
    code: int,
    message: str,
) -> None:
    from scripts import score_policy_v1_report as module

    monkeypatch.setattr(module, "git_state", lambda repository: ("b" * 40, True))
    paths = _with_runtime(build_collection(), change).write(tmp_path)

    assert module.main(score_argv(paths, tmp_path / "a.json")) == code
    assert message in capsys.readouterr().err
    assert not (tmp_path / "a.json").exists()


def test_a_formal_reanalysis_refuses_an_omitted_divergence(
    formal: SyntheticCollection, tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    from scripts import score_policy_v1_report as module

    monkeypatch.setattr(module, "git_state", lambda repository: ("b" * 40, True))
    paths = _with_runtime(formal, _omitted).write(tmp_path)

    assert module.main(score_argv(paths, tmp_path / "f.json", inventory=True, formal=True)) == 3
    assert not (tmp_path / "f.json").exists()


def test_a_coherent_divergence_is_still_accepted_in_development(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    from scripts import score_policy_v1_report as module

    def declared(runtime: dict[str, Any]) -> None:
        planned = runtime["planned"]["timeouts_seconds"]["generator"]
        runtime["effective"]["answer_generator"]["timeout_seconds"] = planned + 1
        runtime["plan_divergences"] = [
            {
                "parameter": "answer_generator.timeout_seconds",
                "planned": planned,
                "effective": planned + 1,
            }
        ]

    monkeypatch.setattr(module, "git_state", lambda repository: ("b" * 40, True))
    paths = _with_runtime(build_collection(), declared).write(tmp_path)

    assert module.main(score_argv(paths, tmp_path / "a.json")) == 0
    analysis = json.loads((tmp_path / "a.json").read_text(encoding="utf-8"))
    assert analysis["verification"]["checks"]["runtime_plan_divergences"] == "present"
