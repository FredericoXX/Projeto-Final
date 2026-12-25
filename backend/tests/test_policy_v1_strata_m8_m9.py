"""M8 e M9 por estrato e por família dentro do estrato.

Fixtures técnicas e sintéticas (:mod:`tests.policy_v1_offline_support`): fonte
"real" (DEV-01, DEV-03, DEV-04), "sintética" (DEV-02, com falha técnica na
execução principal de P-e2e) e F14 sintética (DEV-05). Nada aqui é anotação
humana ou resultado da tese.
"""

import copy
import json
from pathlib import Path
from typing import Any

import pytest

from app.evaluation.policy_v1.attribution import attribute_errors
from app.evaluation.policy_v1.conditions import Condition
from app.evaluation.policy_v1.labels import LabelSet
from app.evaluation.policy_v1.metrics import estimation_errors
from app.evaluation.policy_v1.report import load_collection_report, report_bytes, summarize_outcomes
from scripts.score_policy_v1_report import main as score
from tests.policy_v1_offline_support import SyntheticCollection, build_collection, score_argv
from tests.test_policy_v1_evaluation import CATALOG

STRATA = {
    "real": {"DEV-01", "DEV-03", "DEV-04"},
    "synthetic": {"DEV-02"},
    "F14_synthetic": {"DEV-05"},
}
NEW_KEYS = ("estimation_errors_p_e2e", "error_attribution_p_e2e")


@pytest.fixture(scope="module")
def collection() -> SyntheticCollection:
    return build_collection()


def _group(collection: SyntheticCollection, ids: set[str]) -> tuple[dict, dict]:
    archived = load_collection_report(report_bytes(collection.report))
    summaries = summarize_outcomes(archived.outcomes)[Condition.P_E2E]
    gold = {
        label.case_id: label for label in LabelSet.model_validate(collection.adjudication).cases
    }
    return {key: value for key, value in summaries.items() if key in ids}, gold


def _normalized(value: Any) -> Any:
    return json.loads(json.dumps(value, default=str))


def test_each_stratum_gets_m8_and_m9_from_its_own_cases_only(
    collection: SyntheticCollection,
) -> None:
    metrics = collection.report["metrics"]
    for stratum, ids in STRATA.items():
        group, gold = _group(collection, ids)
        assert metrics["by_stratum"][stratum]["estimation_errors_p_e2e"] == _normalized(
            estimation_errors(group, gold)
        ), stratum
        m9 = metrics["by_stratum"][stratum]["error_attribution_p_e2e"]
        assert m9["v1_7_id"] == "M9"
        assert m9["cases"] == len(ids)


def test_the_main_aggregate_keeps_its_values(collection: SyntheticCollection) -> None:
    metrics = collection.report["metrics"]
    group, gold = _group(collection, STRATA["real"])
    # Agregado principal: fontes reais, F14 separado; o formato de M9 não muda.
    assert metrics["estimation_errors_p_e2e"] == _normalized(estimation_errors(group, gold))
    expected = [
        attribution.as_dict()
        for attribution in attribute_errors(
            group,
            gold,
            services=CATALOG["services"],
            catalog_version=CATALOG["version"],
            reference_dates={case["case_id"]: _date(case) for case in collection.cases["cases"]},
        )
    ]
    assert metrics["error_attribution_p_e2e"] == _normalized(expected)
    assert metrics["by_stratum"]["real"]["error_attribution_p_e2e"]["attributions"] == (
        metrics["error_attribution_p_e2e"]
    )


def _date(case: dict[str, Any]) -> Any:
    from datetime import date

    return date.fromisoformat(case["reference_date"])


def test_a_stratum_without_attributable_cases_is_not_measured_not_zero(
    collection: SyntheticCollection,
) -> None:
    synthetic = collection.report["metrics"]["by_stratum"]["synthetic"]
    m9 = synthetic["error_attribution_p_e2e"]
    # DEV-02 falhou tecnicamente na execução principal: fica fora, contado à parte.
    assert m9["status"] == "not_measured"
    assert (m9["cases"], m9["attributable"], m9["technical_failures_primary_run"]) == (1, 0, 1)
    assert "attributions" not in m9
    for name, field in synthetic["estimation_errors_p_e2e"].items():
        if name == "v1_7_id":
            continue
        assert (field["denominator"], field["estimate"]) == (0, None), name


def test_measured_strata_keep_human_inspection_pending(collection: SyntheticCollection) -> None:
    by_stratum = collection.report["metrics"]["by_stratum"]
    f14 = by_stratum["F14_synthetic"]["error_attribution_p_e2e"]
    # Medida, sem erros a atribuir — distinto de não medida.
    assert (f14["status"], f14["attributable"], f14["attributions"]) == ("measured", 1, [])
    for stratum in by_stratum.values():
        for attribution in stratum["error_attribution_p_e2e"].get("attributions", []):
            assert attribution["inspection"]["status"] == "pending"


def test_families_are_reported_within_their_stratum(collection: SyntheticCollection) -> None:
    by_family = collection.report["metrics"]["by_family"]
    assert set(by_family) == {
        "F01:real",
        "F02:real",
        "F11:real",
        "F05:synthetic",
        "F14:F14_synthetic",
    }
    group, gold = _group(collection, {"DEV-03"})
    assert by_family["F02:real"]["estimation_errors_p_e2e"] == _normalized(
        estimation_errors(group, gold)
    )
    assert by_family["F05:synthetic"]["error_attribution_p_e2e"]["status"] == "not_measured"


def test_the_rescoring_reproduces_the_strata_and_lists_them_as_additions_to_older_reports(
    collection: SyntheticCollection, tmp_path: Path
) -> None:
    paths = collection.write(tmp_path / "current")
    assert score(score_argv(paths, tmp_path / "current.json")) == 0
    current = json.loads((tmp_path / "current.json").read_text(encoding="utf-8"))
    assert current["collection_metrics_reproduction"]["status"] == "identical"
    assert current["metrics"]["by_stratum"] == collection.report["metrics"]["by_stratum"]

    # Uma recolha anterior a esta alteração não tinha M8/M9 por grupo: o resto é
    # reproduzido sem diferenças, e as métricas novas aparecem como acréscimos.
    older = copy.deepcopy(collection.report)
    for field in ("by_stratum", "by_family"):
        for group in older["metrics"][field].values():
            for key in NEW_KEYS:
                del group[key]
    paths = collection.write(tmp_path / "older", report=older)
    assert score(score_argv(paths, tmp_path / "older.json")) == 0
    reproduction = json.loads((tmp_path / "older.json").read_text(encoding="utf-8"))[
        "collection_metrics_reproduction"
    ]
    assert reproduction["status"] == "reproduced_with_additions"
    assert reproduction["differences"] == []
    assert {path.rsplit(".", 1)[-1] for path in reproduction["additions"]} == set(NEW_KEYS)


def test_a_changed_archived_value_still_differs(
    collection: SyntheticCollection, tmp_path: Path
) -> None:
    changed = copy.deepcopy(collection.report)
    changed["metrics"]["by_stratum"]["real"]["error_attribution_p_e2e"]["cases"] = 99
    paths = collection.write(tmp_path, report=changed)

    assert score(score_argv(paths, tmp_path / "a.json")) == 0
    reproduction = json.loads((tmp_path / "a.json").read_text(encoding="utf-8"))[
        "collection_metrics_reproduction"
    ]
    assert reproduction["status"] == "differs"
    assert reproduction["differences"] == [
        "$.by_stratum.real.error_attribution_p_e2e.cases"
    ]
