"""Valores dos factos: grafia, cobertura dos âmbitos e critério de publicação."""

import pytest
from fastapi.testclient import TestClient

from app.core.text_normalization import fold_value
from app.schemas.evidence import Competency, Procedure, ProcedureFact, PublishedProvision
from app.services.fact_values import Spelling, uncovered
from tests.diagnosis_support import MATTER, fact, procedure, service
from tests.evidence_support import source
from tests.role_support import create_account_and_login
from tests.test_document_role_authorization import _world
from tests.test_evidence_api import CONFIG
from tests.test_evidence_rules import _item

NORTH = {"campus": "Norte"}


@pytest.mark.parametrize(
    ("left", "right", "same"),
    [
        ("Norte", "norte", True),
        ("  Campus   Norte ", "campus norte", True),
        ("Mar\u00e7o", "MARC\u0327O", True),
        # Sem equivalências por semelhança.
        ("Março", "Marco", False),
        ("Campus Norte", "Norte", False),
        ("1", "1.ª", False),
        ("terceira", "3", False),
    ],
)
def test_only_spelling_is_ignored(left: str, right: str, same: bool) -> None:
    assert (fold_value(left) == fold_value(right)) is same


def test_values_take_the_configured_spelling() -> None:
    spelling = Spelling.configured([Procedure.model_validate(procedure(fact("campus", ["Norte"])))])
    assert spelling.of("campus", "NORTE") == "Norte" and spelling.lists("campus", " norte")
    # Um valor alheio às opções não é convertido em nenhuma delas.
    assert spelling.of("campus", "Leste") == "Leste" and not spelling.lists("campus", "Leste")
    assert spelling.lists("outro", "x") and spelling.of("outro", "X") == spelling.of("outro", "x")


def test_repeated_options_are_rejected() -> None:
    with pytest.raises(ValueError):
        ProcedureFact.model_validate(fact("campus", ["Norte", "Norte"]))


def test_equivalent_options_stay_readable_but_are_not_accepted() -> None:
    """Uma versão guardada tem de abrir. Só a publicação e o diagnóstico a recusam."""
    both = fact("campus", ["Norte", "norte"])
    assert ProcedureFact.model_validate(both).options == ["Norte", "norte"]
    assert _gap([procedure(both)]) == "campus"


def _gap(
    procedures: list[dict], scope: dict | None = None, *services: tuple[PublishedProvision, dict]
) -> str | None:
    return uncovered(
        [Procedure.model_validate(p) for p in procedures],
        [_item(scope=scope or {}), *(item for item, _ in services)],
        [
            Competency.model_validate(service(str(item.id), "a", **fields))
            for item, fields in services
        ],
    )


def test_every_scope_value_must_be_an_option() -> None:
    campus = procedure(fact("campus", ["Norte", "Sul"]))
    assert _gap([campus], NORTH) is None and _gap([], NORTH) is None
    for facts in ([], [fact("campus")], [fact("campus", ["Sul"])], [fact("campus", ["norte"])]):
        assert _gap([procedure(*facts)], NORTH) == "campus"
        assert _gap([procedure(*facts)], {}, (_item(), {"scope": NORTH})) == "campus"
        assert _gap([procedure(*facts)], {}, (_item(scope=NORTH), {})) == "campus"


def test_a_service_is_covered_by_every_procedure_with_its_matter() -> None:
    campus, plain = procedure(fact("campus", ["Norte"])), procedure(code="outro")
    # Uma disposição pode servir só um deles; o serviço é avaliado com os factos de ambos.
    assert _gap([campus, plain], NORTH) is None
    assert _gap([campus, plain], {}, (_item(), {"scope": NORTH})) == "campus"
    elsewhere = procedure(code="outro", matters=["dispensa"])
    assert _gap([campus, elsewhere], {}, (_item(), {"scope": NORTH})) is None
    assert _gap([campus], {}, (_item(), {"scope": NORTH, "matter": "sem_procedimento"})) is None


def test_procedures_share_one_spelling() -> None:
    first = procedure(fact("campus", ["Norte"]))
    second = procedure(fact("campus", ["norte"]), code="outro", matters=["dispensa"])
    assert _gap([first, second]) == "campus"
    assert _gap([first], {}, (_item(), {"matter": MATTER.upper()})) == "matter"
    assert _gap([first, procedure(code="outro", matters=[MATTER.upper()])]) == "matter"


def test_publication_requires_covered_scopes(client: TestClient) -> None:
    admin, manager = _world(client)
    _, rule = source(client, manager, "Regra fictícia de matrícula.", scope=NORTH)
    headers, _ = create_account_and_login(client, admin, role="student")

    def attempt(procedures: list[dict], who: dict[str, str] = manager):
        data = {
            "provision_ids": [rule],
            "relations": [],
            "services": [service(rule, "a")],
            "material_facts": ["campus"] if procedures else [],
            "procedures": procedures,
            "restricted_subjects": [],
        }
        return client.post(CONFIG, headers=who, json=data)

    refused = attempt([procedure(fact("campus", ["Sul"]))])
    assert refused.status_code == 422 and "campus" in refused.text
    repeated = attempt([procedure(fact("campus", ["Norte", "norte"]))])
    assert repeated.status_code == 422 and "campus" in repeated.text
    # Só o gestor recebe o motivo.
    denied = attempt([procedure(fact("campus", ["Sul"]))], headers)
    assert denied.status_code == 403 and "campus" not in denied.text
    # Sem procedimentos, a publicação continua a servir só a pesquisa.
    assert attempt([]).status_code == 201
    assert attempt([procedure(fact("campus", ["Norte", "Sul"]))]).status_code == 201
