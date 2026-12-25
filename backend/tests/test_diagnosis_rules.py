"""Suficiência, conflito, precedência por afirmação e apoio sob cada resposta."""

from datetime import date, timedelta
from uuid import UUID

import pytest

from app.decision.estimators.diagnosis import (
    ClaimDraft,
    DependencyDraft,
    EvidenceDraft,
    IncompatibilityDraft,
    PropositionDraft,
)
from app.schemas.diagnosis import REQUEST_MEANING, ClaimRecord, Refusal
from app.schemas.evidence import PublishedProvision, Relation
from app.services.diagnosis_rules import (
    ClaimRules,
    ReplyResult,
    Support,
    access_record,
    reply_dependent_support,
)
from app.services.evidence_service import AuthorizedView
from tests.test_evidence_rules import DAY, _config, _item

OLD = DAY - timedelta(days=1)


def _claim(name: str = "c", core: bool = True, reading: str | None = None) -> ClaimDraft:
    return ClaimDraft(
        id=name, text=name, core=core, interpretation=reading, requires_record=False
    )


def _yes(name: str, item: PublishedProvision, extent="full", **conditions: str) -> Support:
    return Support(
        name, extent, item.id, conditions={k: frozenset(v.split()) for k, v in conditions.items()}
    )


def _rules(
    *supports: Support,
    items: list[PublishedProvision],
    against: tuple[str, str] | None = None,
    claims: list[ClaimDraft] | None = None,
    owner: dict[str, str] | None = None,
    relations: list[Relation] | None = None,
    depends: dict[str, list[str]] | None = None,
    denied: tuple[str, ...] = (),
) -> ClaimRules:
    config = _config(*items)
    config.relations = relations or []
    names = dict.fromkeys(s.proposition for s in supports)
    evidence = EvidenceDraft(
        propositions=[
            PropositionDraft(id=n, claim=(owner or {}).get(n, "c"), text=n) for n in names
        ],
        supports=[],
        dependencies=[DependencyDraft(claim=k, facts=v) for k, v in (depends or {}).items()],
        incompatible=[IncompatibilityDraft(first=against[0], second=against[1])]
        if against
        else [],
    )
    view = AuthorizedView(config, [], config, config.provisions)
    admitted: list[UUID] = [i.id for i in items]
    return ClaimRules(view, admitted, DAY, claims or [_claim()], evidence, supports, denied)


def _governs(winner: PublishedProvision, loser: PublishedProvision) -> Relation:
    return Relation(
        relation_type="refers_to",
        from_provision=loser.id,
        to_provision=winner.id,
        stated_in=loser.id,
        prevails=winner.id,
        effective_from=DAY,
        status="documented",
    )


def _with_authority(**fields) -> PublishedProvision:
    item = _item(**fields)
    item.instrument = item.instrument.model_copy(
        update={"authority_status": "documented", "authority_source": "Mandato fictício"}
    )
    return item


# --- Suficiência ---------------------------------------------------------------


def test_sufficiency_of_each_kind_of_support() -> None:
    good, ended = _item(), _item(effective_until=OLD)
    doubtful = _item(evidence_status="unverified")
    cases = [
        ([_yes("p", good)], "full", None),
        ([_yes("p", good, "partial")], "separable_partial", "no_evidence"),
        ([_yes("p", doubtful)], "unresolved", "unverified_evidence"),
        ([_yes("p", ended)], "insufficient", "no_evidence"),
        ([], "insufficient", "no_evidence"),
        # Uma prova em vigor chega, mesmo ao lado de outra por verificar.
        ([_yes("p", good), _yes("p", doubtful)], "full", None),
        ([_yes("p", good, "partial"), _yes("q", doubtful)], "separable_partial", "no_evidence"),
    ]
    for supports, expected, reason in cases:
        record = _rules(*supports, items=[good, ended, doubtful]).record("c", {}, [])
        assert (record.sufficiency, record.gap and record.gap.reason) == (expected, reason)
        assert record.conflict == "none" and record.precedence == "not_applicable"


def test_support_for_another_case_or_with_an_unknown_condition() -> None:
    scoped, general = _item(scope={"phase": "3"}), _item()
    rules = _rules(_yes("p", scoped), _yes("q", general, group="a"), items=[scoped, general])
    assert rules.evaluate("c", {}).sufficiency == "insufficient"
    assert rules.missing_facts({}) == {"phase": ["c"], "group": ["c"]}
    assert rules.evaluate("c", {"phase": "3"}).propositions == ("p",)
    assert rules.evaluate("c", {"phase": "1", "group": "b"}).sufficiency == "insufficient"
    assert rules.missing_facts({"phase": "1", "group": "b"}) == {}
    assert rules.values("phase") == {"3"} and rules.values("group") == {"a"}


def test_a_denied_claim_receives_no_support() -> None:
    item = _item()
    rules = _rules(_yes("p", item), items=[item], denied=("c",))
    record = rules.record("c", {}, [])
    assert record.sufficiency == "insufficient" and record.propositions == []
    assert rules.missing_facts({}) == {}


# --- Conflito e precedência ------------------------------------------------------


def test_conflict_values() -> None:
    a, b = _with_authority(), _with_authority()
    ended = _item(effective_until=OLD)
    other = _item(scope={"phase": "1"})
    this = _item(scope={"phase": "3"})
    pair = ("p", "q")
    cases = [
        ([a, b], "unresolved", "unverified", "unresolved"),
        # Uma das fontes já não vigora.
        ([a, ended], "resolved", "not_applicable", "full"),
        # Âmbitos disjuntos: as duas afirmações valem, para casos diferentes.
        ([this, other], "apparent", "not_applicable", "full"),
    ]
    for (one, two), conflict, order, sufficiency in cases:
        rules = _rules(_yes("p", one), _yes("q", two), items=[one, two], against=pair)
        result = rules.evaluate("c", {"phase": "3"})
        found = (result.conflict, result.precedence, result.sufficiency)
        assert found == (conflict, order, sufficiency)
        assert set(result.conflicting) == {one.id, two.id} and result.prevails is None
    # Condições textuais incompatíveis também separam os casos.
    rules = _rules(_yes("p", a, group="x"), _yes("q", b, group="y"), items=[a, b], against=pair)
    assert rules.evaluate("c", {}).conflict == "apparent"


def test_precedence_compares_only_the_sources_that_disagree() -> None:
    first, second = _with_authority(), _with_authority()
    calendar = _with_authority()
    supports = [_yes("p", first), _yes("q", second), _yes("q", calendar)]
    relations = [_governs(calendar, first)]
    rules = _rules(
        *supports, items=[first, second, calendar], against=("p", "q"), relations=relations
    )
    result = rules.evaluate("c", {})
    assert (result.conflict, result.precedence) == ("resolved", "established")
    assert result.prevails == calendar.id and result.propositions == ("q",)
    assert result.sufficiency == "full"
    # A ordem das proposições não altera o resultado.
    mirror = _rules(
        *supports, items=[first, second, calendar], against=("q", "p"), relations=relations
    )
    assert mirror.evaluate("c", {}) == result
    # Uma fonte contrária que não cede mantém o conflito.
    rebel = _with_authority()
    rules = _rules(
        *supports,
        _yes("p", rebel),
        items=[first, second, calendar, rebel],
        against=("p", "q"),
        relations=relations,
    )
    assert rules.evaluate("c", {}).conflict == "unresolved"
    # Sem documento que o estabeleça, a data mais recente não decide.
    rules = _rules(*supports, items=[first, second, calendar], against=("p", "q"))
    assert rules.evaluate("c", {}).precedence == "unverified"


def test_unverified_source_keeps_a_conflict_open_and_never_prevails() -> None:
    first, doubtful = _with_authority(), _with_authority(evidence_status="unverified")
    rules = _rules(
        _yes("p", first),
        _yes("q", doubtful),
        items=[first, doubtful],
        against=("p", "q"),
        relations=[_governs(doubtful, first)],
    )
    result = rules.evaluate("c", {})
    assert result.conflict == result.sufficiency == "unresolved"
    # As duas causas ficam registadas: o conflito e a falta de verificação.
    record = rules.record("c", {}, [])
    assert record.conflict == "unresolved" and record.gap
    assert (record.gap.reason, record.gap.closed_by) == ("unverified_evidence", "institution")
    # Entre duas fontes verificadas, a causa é só o conflito.
    other = _with_authority()
    record = _rules(
        _yes("p", first), _yes("q", other), items=[first, other], against=("p", "q")
    ).record("c", {}, [])
    assert record.conflict == "unresolved" and record.gap
    assert record.gap.reason == "unresolved_conflict"


def test_conflict_between_verified_sources_is_not_a_lack_of_verification() -> None:
    first, second = _with_authority(), _with_authority()
    doubtful = _with_authority(evidence_status="unverified")
    items = [first, second, doubtful]

    def gap(*supports: Support, relations: list[Relation] | None = None) -> str:
        rules = _rules(*supports, items=items, against=("p", "q"), relations=relations)
        record = rules.record("c", {}, [])
        assert record.conflict == "unresolved" and record.gap
        assert record.precedence == "unverified" and record.gap.closed_by == "institution"
        # O estado da fonte por verificar continua visível: ficam as duas causas.
        states = rules.report({}).validity
        assert states[doubtful.id].status == "unverified"
        assert states[first.id].status == states[second.id].status == "applicable"
        return record.gap.reason

    assert gap(_yes("p", first), _yes("q", second)) == "unresolved_conflict"
    # O conflito subsiste sem a fonte por verificar, de que lado ela estiver.
    for side in ("p", "q"):
        both = (_yes("p", first), _yes("q", second), _yes(side, doubtful))
        assert gap(*both) == "unresolved_conflict"
    assert gap(_yes("p", first), _yes("q", doubtful)) == "unverified_evidence"
    # A precedência resolve o que está verificado. Só a outra fonte o mantém em aberto.
    settled = [_governs(first, second)]
    both = (_yes("p", first), _yes("q", second), _yes("q", doubtful))
    assert gap(*both, relations=settled) == "unverified_evidence"


# --- Apoio sob cada resposta -------------------------------------------------------


def _result(status) -> ReplyResult:
    return ReplyResult("x", status, ())


@pytest.mark.parametrize(
    ("supply", "statuses", "expected"),
    [
        ("yes", ["supported", "unsupported"], "yes"),
        ("yes", ["supported", "undetermined"], "yes"),
        ("yes", ["unsupported", "unsupported"], "no"),
        ("yes", ["unsupported", "undetermined"], "undetermined"),
        ("yes", [], "undetermined"),
        ("no", ["supported"], "not_applicable"),
        ("undetermined", ["supported"], "not_applicable"),
    ],
)
def test_reply_dependent_support(supply, statuses: list, expected: str) -> None:
    assert reply_dependent_support(supply, [_result(s) for s in statuses]) == expected


def test_open_reply_set_never_reads_as_no_support() -> None:
    assert reply_dependent_support("yes", [_result("unsupported")], False) == "undetermined"
    assert reply_dependent_support("yes", [_result("supported")], False) == "yes"


def test_each_fact_is_assessed_on_its_own() -> None:
    item = _item()
    both = _yes("p", item, phase="1", group="a")
    rules = _rules(both, items=[item])
    # Só os dois factos juntos permitiriam responder: nenhum justifica a pergunta.
    assert rules.reply("phase", "1", ["c"], {}).status == "unsupported"
    assert rules.reply("group", "a", ["c"], {}).status == "unsupported"
    assert rules.reply("group", "a", ["c"], {"phase": "1"}).status == "supported"


def test_reply_concerns_core_claims_or_all_dependent_ones() -> None:
    item = _item()
    rules = _rules(
        _yes("p", item, phase="1"),
        items=[item],
        claims=[_claim("c", core=False), _claim("d")],
        depends={"d": ["phase"]},
    )
    assert rules.reply("phase", "1", ["c"], {}).status == "supported"
    assert rules.reply("phase", "1", ["c", "d"], {}).status == "unsupported"


def test_interpretations_are_resolved_like_a_missing_fact() -> None:
    item, doubtful = _item(), _item(evidence_status="unverified")
    rules = _rules(
        _yes("p", item),
        _yes("q", doubtful),
        items=[item, doubtful],
        claims=[_claim("a", reading="i1"), _claim("b", reading="i2")],
        owner={"p": "a", "q": "b"},
    )
    assert rules.missing_facts({}) == {REQUEST_MEANING: ["a", "b"]}
    replies = [rules.reply(REQUEST_MEANING, i, ["a", "b"], {}) for i in ("i1", "i2", "i3")]
    assert [r.status for r in replies] == ["supported", "undetermined", "unsupported"]


# --- Registo de acesso -----------------------------------------------------------------


def _record(name: str, sufficiency) -> ClaimRecord:
    return ClaimRecord(
        id=name,
        text=name,
        core=True,
        interpretation=None,
        sufficiency=sufficiency,
        gap=None,
        propositions=[],
        conflict="none",
        precedence="not_applicable",
    )


@pytest.mark.parametrize(
    ("other", "expected"),
    [
        ("full", "yes"),
        ("separable_partial", "yes"),
        ("unresolved", "undetermined"),
        ("insufficient", "no"),
        (None, "no"),
    ],
)
def test_separable_answer_ignores_the_refused_claims(other, expected: str) -> None:
    claims = [_record("a", "full")] + ([_record("b", other)] if other else [])
    refusal = Refusal(ground="institutional_source", claims=["a"])
    record = access_record([refusal], claims)
    assert (record.needed_item_unauthorized, record.separable_answer) == ("yes", expected)
    nothing = access_record([], claims)
    assert nothing.needed_item_unauthorized == "not_established"
    assert nothing.separable_answer == "not_applicable"


def test_reference_day_is_the_only_clock() -> None:
    assert DAY == date(2026, 10, 1)
    item = _item(effective_until=DAY)
    assert _rules(_yes("p", item), items=[item]).evaluate("c", {}).sufficiency == "full"
