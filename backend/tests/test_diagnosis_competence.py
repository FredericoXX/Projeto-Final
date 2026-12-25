"""D1 e D2: distribuição, conclusão e lacunas da competência."""

from datetime import timedelta
from itertools import product
from typing import Any, Literal

import pytest

from app.schemas.diagnosis import REQUEST_MEANING, CompetenceRecord
from app.schemas.evidence import Competency, Configuration, PublishedProvision, Relation
from app.services.diagnosis_competence import KnownFacts, diagnose_competence
from app.services.evidence_rules import assess
from app.services.evidence_service import AuthorizedView
from tests.test_evidence_rules import DAY, _config, _item, _proof, _query

PHASE = {"phase": "3"}


def _entry(source: PublishedProvision, service: str, kind="act", **fields) -> Competency:
    return _proof(source.id, service, kind).model_copy(update={"scope": {}} | fields)


def _view(
    items: list[PublishedProvision],
    entries: list[Competency],
    hidden: list[PublishedProvision] | None = None,
    hidden_entries: list[Competency] | None = None,
    withheld: list[Relation] | None = None,
) -> AuthorizedView:
    """Vista do requerente e, só para a salvaguarda, o que lhe está vedado."""
    config, active = _config(*items), _config(*items, *(hidden or []))
    config.services = entries
    active.services = [*entries, *(hidden_entries or [])]
    active.relations = withheld or []
    return AuthorizedView(config, withheld or [], active, active.provisions)


def _run(view: AuthorizedView, *kinds, facts: KnownFacts | None = None) -> CompetenceRecord:
    record = diagnose_competence(
        view, DAY, "enrollment", kinds or ("act",), facts or KnownFacts(PHASE)
    )
    _check_coherence(record)
    return record


def _summary(record: CompetenceRecord) -> tuple:
    assert record.basis
    return record.status, record.services, record.basis.distribution, record.basis.conclusion


def _gaps(record: CompetenceRecord) -> list[tuple]:
    assert record.basis
    return [
        (g.kind, g.fact or g.service or g.intervention, g.decisive) for g in record.basis.gaps
    ]


def test_d1_distinguishes_every_distribution() -> None:
    a, b = _item(), _item()
    both = ("act", "determination")
    cases = [
        ([_entry(a, "a"), _entry(a, "a", "determination")],
         ("documented_one_service", ["a"], "single", "settled")),
        ([_entry(a, "a"), _entry(b, "b", "determination")],
         ("documented_several_services", ["a", "b"], "split", "settled")),
        ([_entry(s, n, k) for s, n in ((a, "a"), (b, "b")) for k in both],
         ("documented_several_services", ["a", "b"], "tied", "settled")),
        ([_entry(a, "a")], ("not_documented", [], "partial", "open")),
        ([], ("not_documented", [], "none", "open")),
    ]
    for entries, expected in cases:
        assert _summary(_run(_view([a, b], entries), *both)) == expected
    partial = _run(_view([a], [_entry(a, "a")]), *both)
    assert _gaps(partial) == [("absent_proof", "determination", True)]
    assert partial.basis and partial.basis.coverage[0].services == ["a"]
    assert diagnose_competence(_view([a], []), DAY, None, [], KnownFacts()).basis is None


def test_d1_restricted_proof_is_never_visible_in_a_shared_distribution() -> None:
    a, b, secret = _item(), _item(), _item()
    entries = [_entry(a, "a"), _entry(b, "b", "determination")]
    extra = _entry(secret, "a", "determination")
    both = ("act", "determination")
    student = _run(_view([a, b], entries, [secret], [extra]), *both)
    assert student == _run(_view([a, b], entries), *both)
    assert _summary(student)[2:] == ("split", "settled")
    staff = _run(_view([a, b, secret], [*entries, extra]), *both)
    assert _summary(staff) == ("documented_one_service", ["a"], "single", "settled")


def test_restricted_proof_behind_a_single_service_has_no_stated_cause() -> None:
    own, secret = _item(), _item()
    record = _run(_view([own], [_entry(own, "a")], [secret], [_entry(secret, "b")]))
    assert _summary(record) == ("not_documented", [], "undetermined", "open")
    assert _gaps(record) == [("undetermined", None, True)]
    assert record.basis and record.basis.coverage == [] and record.basis.outcomes == []
    raw = record.model_dump_json()
    assert not any(str(p.id) in raw for p in (own, secret))
    # O mesmo resultado, sem qualquer restrição, quando o assunto não foi identificado.
    assert record == diagnose_competence(_view([own], []), DAY, None, ["act"], KnownFacts())


def test_restricted_proof_only_without_visible_proof_reads_as_absence() -> None:
    secret = _item()
    record = _run(_view([], [], [secret], [_entry(secret, "a")]))
    assert record == _run(_view([], []))
    assert _gaps(record) == [("absent_proof", "act", True)]


def test_a_visible_doubt_hides_whether_a_restricted_proof_also_exists() -> None:
    own, doubtful, secret = _item(), _item(evidence_status="unverified"), _item()
    entries = [_entry(own, "a"), _entry(doubtful, "b")]
    with_secret = _run(_view([own, doubtful], entries, [secret], [_entry(secret, "c")]))
    assert with_secret == _run(_view([own, doubtful], entries))


def test_d2_missing_fact_that_changes_the_service() -> None:
    a, b = _item(), _item()
    view = _view([a, b], [_entry(a, "a"), _entry(b, "b", scope={"campus": "Norte"})])
    # `evaluate` mantém o contrato do Momento 8 e não assinala a dúvida.
    current = assess(view.configuration, _query("act"), (), view.active).competence
    assert current.status == "documented_one_service"

    facts = KnownFacts(PHASE, options={"campus": ["Norte", "Sul"]})
    record = _run(view, facts=facts)
    assert _summary(record) == ("not_documented", [], "single", "open")
    assert _gaps(record) == [("missing_fact", "campus", True)]
    assert record.basis
    assert [(o.replies["campus"], o.services) for o in record.basis.outcomes] == [
        ("Norte", ["a", "b"]),
        ("Sul", ["a"]),
    ]
    # Sem opções configuradas, avalia-se também outro valor.
    record = _run(view)
    assert record.basis
    assert [(o.replies["campus"], o.services) for o in record.basis.outcomes] == [
        ("Norte", ["a", "b"]),
        (None, ["a"]),
    ]
    for value, services in (("Norte", ["a", "b"]), ("Sul", ["a"])):
        known = _run(view, facts=KnownFacts(PHASE | {"campus": value}))
        assert known.services == services and known.basis
        assert known.basis.conclusion == "settled"
    # O pedido limita as hipóteses às que não envolvem B.
    narrowed = _run(view, facts=KnownFacts(PHASE, {"campus": ["Sul", "Leste"]}))
    assert _summary(narrowed) == ("documented_one_service", ["a"], "single", "settled")


def test_d2_missing_fact_that_does_not_change_the_service() -> None:
    source = _item()
    entries = [_entry(source, "a", scope={"phase": n}) for n in ("2", "3")]
    view = _view([source], entries)
    closed = _run(view, facts=KnownFacts(options={"phase": ["2", "3"]}))
    assert _summary(closed) == ("documented_one_service", ["a"], "single", "settled")
    assert _gaps(closed) == [("missing_fact", "phase", False)]
    # Uma fase possível que nenhuma prova cobre impede a conclusão.
    for facts in (KnownFacts(options={"phase": ["1", "2", "3"]}), KnownFacts()):
        assert _summary(_run(view, facts=facts))[::3] == ("not_documented", "open")
        assert _gaps(_run(view, facts=facts)) == [("missing_fact", "phase", True)]


@pytest.mark.parametrize("where", ["entry", "provision"])
def test_d2_relevant_unverified_proof(where: str) -> None:
    own = _item()
    other = _item(evidence_status="unverified" if where == "provision" else "verified")
    doubtful = _entry(other, "b", status="unverified" if where == "entry" else "documented")
    record = _run(_view([own, other], [_entry(own, "a"), doubtful]))
    assert _summary(record) == ("not_documented", [], "single", "open")
    assert _gaps(record) == [("unverified_proof", "b", True)]
    # Única prova, por verificar: não é ausência de prova.
    alone = _run(_view([other], [doubtful]))
    assert _summary(alone) == ("not_documented", [], "none", "open")
    assert _gaps(alone) == [("unverified_proof", "b", True)]


def test_d2_doubt_about_several_services_keeps_the_value_open() -> None:
    a, b, c = _item(), _item(), _item(evidence_status="unverified")
    entries = [_entry(a, "a"), _entry(b, "b", "determination"), _entry(c, "a", "determination")]
    record = _run(_view([a, b, c], entries), "act", "determination")
    assert _summary(record) == ("documented_several_services", ["a", "b"], "split", "open")


def test_d2_doubt_that_cannot_change_the_service_is_not_decisive() -> None:
    own, other = _item(), _item(evidence_status="unverified")
    both = ("act", "determination")
    entries = [_entry(own, "a", k) for k in both] + [_entry(other, "b")]
    record = _run(_view([own, other], entries), *both)
    assert _summary(record) == ("documented_one_service", ["a"], "single", "settled")
    assert _gaps(record) == [("unverified_proof", "b", False)]
    # Duas dúvidas que só juntas completam o serviço B são ambas decisivas.
    entries.append(_entry(other, "b", "determination"))
    record = _run(_view([own, other], entries), *both)
    assert _summary(record)[::3] == ("not_documented", "open")
    assert [g[2] for g in _gaps(record)] == [True, True]


@pytest.mark.parametrize(
    "fields",
    [
        {"matter": "other"},
        {"intervention_kind": "determination"},
        {"scope": {"phase": "1"}},
        {"valid_until": DAY - timedelta(days=1)},
        {"valid_from": DAY + timedelta(days=1)},
        {"source_provision": None, "status": "unverified"},
    ],
)
@pytest.mark.parametrize("status", ["documented", "unverified"])
def test_irrelevant_proof_never_invalidates_a_single_service(status: str, fields: dict) -> None:
    own, other = _item(), _item()
    entry = _entry(other, "b", **({"status": status} | fields))
    record = _run(_view([own, other], [_entry(own, "a"), entry]))
    assert _summary(record) == ("documented_one_service", ["a"], "single", "settled")
    assert _gaps(record) == []


def test_withheld_change_reads_as_visible_proof_to_verify() -> None:
    own, other, secret = _item(), _item(), _item()
    link = Relation(
        relation_type="replaces",
        from_provision=secret.id,
        to_provision=other.id,
        stated_in=secret.id,
        effective_from=DAY,
        status="documented",
    )
    entries = [_entry(own, "a"), _entry(other, "b")]
    record = _run(_view([own, other], entries, [secret], [], [link]))
    unverified = other.model_copy(update={"evidence_status": "unverified"})
    assert record == _run(_view([own, unverified], entries))
    assert str(secret.id) not in record.model_dump_json()


@pytest.mark.parametrize("restricted", [True, False])
@pytest.mark.parametrize("evidence", ["verified", "unverified"])
def test_provision_that_starts_later_never_invalidates_a_single_service(
    evidence: str, restricted: bool
) -> None:
    own = _item()
    entries = [_entry(own, "a")]
    for days, counts in ((0, True), (1, False)):
        later = _item(evidence_status=evidence, effective_from=DAY + timedelta(days=days))
        extra = _entry(later, "b")
        view = (
            _view([own], entries, [later], [extra])
            if restricted
            else _view([own, later], [*entries, extra])
        )
        record = _run(view)
        if counts:
            assert record.status != "documented_one_service"
        else:
            assert record == _run(_view([own], entries))
            assert _summary(record) == ("documented_one_service", ["a"], "single", "settled")


@pytest.mark.parametrize("kind", ["amends", "replaces"])
@pytest.mark.parametrize("evidence", ["verified", "unverified"])
@pytest.mark.parametrize("instrument_type", ["law", "regulation"])
def test_withheld_change_to_an_undated_proof_keeps_the_conclusion_open(
    instrument_type: str,
    evidence: str,
    kind: Literal["amends", "replaces"],
) -> None:
    instrument = _item().instrument.model_copy(update={"instrument_type": instrument_type})
    a, b, secret = _item(), _item(), _item()
    undated = _item(instrument=instrument, evidence_status=evidence)
    link = Relation(
        relation_type=kind,
        from_provision=secret.id,
        to_provision=undated.id,
        stated_in=secret.id,
        effective_from=DAY,
        status="documented",
    )
    items, both = [a, b, undated], ("act", "determination")
    entries = [
        _entry(a, "a"),
        _entry(b, "b", "determination"),
        _entry(undated, "a", "determination"),
    ]
    # Sem a mudança, a exceção aprovada admite a prova sem data, com reserva.
    alone = _run(_view(items, entries), *both)
    assert _summary(alone) == ("documented_one_service", ["a"], "single", "settled")
    assert alone.basis and alone.basis.reservations == [undated.id]

    record = _run(_view(items, entries, [secret], [], [link]), *both)
    assert _summary(record) == ("documented_several_services", ["a", "b"], "split", "open")
    assert _gaps(record) == [("unverified_proof", "a", True)]
    assert record.basis and record.basis.gaps[0].provision == undated.id
    # O mesmo registo de uma prova com data, por verificar, sem qualquer restrição.
    dated = undated.model_copy(update={"effective_from": DAY, "evidence_status": "unverified"})
    assert record == _run(_view([a, b, dated], entries), *both)
    assert str(secret.id) not in record.model_dump_json()

    # Uma mudança futura não tem efeito neste pedido.
    future = link.model_copy(update={"effective_from": DAY + timedelta(days=1)})
    assert _run(_view(items, entries, [secret], [], [future]), *both) == alone


def test_confirmed_proof_without_start_keeps_its_reservation() -> None:
    law = _item().instrument.model_copy(update={"instrument_type": "law"})
    source = _item(instrument=law, evidence_status="unverified")
    record = _run(_view([source], [_entry(source, "a")]))
    assert _summary(record) == ("documented_one_service", ["a"], "single", "settled")
    assert record.basis and record.basis.reservations == [source.id]


def test_confirming_only_one_of_two_doubts_can_change_the_service() -> None:
    a, b, doubtful, other = _item(), _item(), _item(), _item()
    entries = [
        _entry(a, "a"),
        _entry(b, "b", "determination"),
        _entry(doubtful, "a", "determination", status="unverified"),
        _entry(other, "b", status="unverified"),
    ]
    # Nenhuma ou ambas: dois serviços. Só uma delas: um serviço único.
    record = _run(_view([a, b, doubtful, other], entries), "act", "determination")
    assert _summary(record) == ("documented_several_services", ["a", "b"], "split", "open")
    assert [g[2] for g in _gaps(record)] == [True, True]


def test_too_many_combinations_leave_the_conclusion_open() -> None:
    own, other = _item(), _item()
    scope = {f"fact{n}": "x" for n in range(9)}
    record = _run(_view([own, other], [_entry(own, "a"), _entry(other, "b", scope=scope)]))
    assert _summary(record)[::3] == ("not_documented", "open")
    assert all(decisive for _, _, decisive in _gaps(record))
    assert record.basis and record.basis.outcomes == []


KINDS = ("act", "determination")


def _oracle(entries: list[tuple[str, str, str, str | None]], replies: tuple[str, ...]) -> tuple:
    """Avaliação direta de todas as respostas e de todos os subconjuntos de dúvidas.

    Com vários serviços, conta também o que cada um cobre (C3a).
    """

    def outcome(chosen, reply: str) -> tuple:
        cover: dict[str, set[str]] = {}
        for service, kind, _, campus in chosen:
            if campus in (None, reply):
                cover.setdefault(service, set()).add(kind)
        if set().union(*cover.values()) != set(KINDS):
            return ("not_documented",), {}
        whole = sorted(s for s, kinds in cover.items() if kinds == set(KINDS))
        if len(whole) == 1:
            return ("documented_one_service", *whole), {}
        named = whole or sorted(cover)
        return ("documented_several_services", *named), {s: frozenset(cover[s]) for s in named}

    sure = [e for e in entries if e[2] == "documented"]
    doubts = [e for e in entries if e[2] == "unverified"]
    results = [
        outcome([*sure, *(d for d, keep in zip(doubts, mask, strict=True) if keep)], reply)
        for reply in replies
        for mask in product([False, True], repeat=len(doubts))
    ]
    found = {value for value, _ in results}
    base = {outcome(sure, reply)[0] for reply in replies}
    stable = all(cover == results[0][1] for _, cover in results)
    if len(found) == 1 and found != {("not_documented",)} and stable:
        return next(iter(found)), "settled"
    if len(base) == 1 and next(iter(base))[0] == "documented_several_services":
        return next(iter(base)), "open"
    return ("not_documented",), "open"


def test_value_agrees_with_the_direct_evaluation_of_every_reply() -> None:
    """Quatro provas possíveis (dois serviços, dois tipos), em cinco estados: 625 casos."""
    states: list[tuple[str, str | None] | None] = [
        None,
        ("documented", None),
        ("documented", "Norte"),
        ("unverified", None),
        ("unverified", "Norte"),
    ]
    sources = [_item() for _ in range(4)]
    slots = list(product(("a", "b"), KINDS))
    facts = KnownFacts(options={"campus": ["Norte", "Sul"]})
    seen = set()
    for chosen in product(states, repeat=4):
        rows = [(s, k, *c) for (s, k), c in zip(slots, chosen, strict=True) if c]
        entries = [
            _entry(p, s, k, status=c[0], scope={"campus": c[1]} if c[1] else {})
            for p, (s, k), c in zip(sources, slots, chosen, strict=True)
            if c
        ]
        record = _run(_view(sources, entries), *KINDS, facts=facts)
        assert record.basis
        expected = _oracle(rows, ("Norte", "Sul"))
        assert ((record.status, *record.services), record.basis.conclusion) == expected, rows
        seen.add((record.status, record.basis.conclusion))
    assert len(seen) == 4


def test_configuration_is_not_modified_by_the_hypotheses() -> None:
    own, other = _item(), _item(evidence_status="unverified")
    view = _view([own, other], [_entry(own, "a"), _entry(other, "b", status="unverified")])
    before = Configuration.model_validate(view.configuration.model_dump())
    _run(view)
    assert view.configuration == before


# --- Provas restritas, relações e interpretações --------------------------------------

CAMPUS = KnownFacts(PHASE, options={"campus": ["Norte", "Sul"]})
NORTH = {"campus": "Norte"}


def _is_neutral(record: CompetenceRecord) -> bool:
    return record == diagnose_competence(_view([], []), DAY, None, ["act"], KnownFacts())


def test_configured_options_are_assessed_even_if_no_visible_proof_uses_them() -> None:
    own, secret = _item(), _item()
    view = _view([own], [_entry(own, "a")], [secret], [_entry(secret, "b", scope=NORTH)])
    assert _is_neutral(_run(view, facts=CAMPUS))
    north, south = (
        _run(view, facts=KnownFacts(PHASE | {"campus": value}, options=CAMPUS.options))
        for value in ("Norte", "Sul")
    )
    assert _is_neutral(north)
    assert _summary(south) == ("documented_one_service", ["a"], "single", "settled")
    # Só as hipóteses do pedido contam, e um facto sem efeito não é uma lacuna.
    narrowed = KnownFacts(PHASE, {"campus": ["Sul"]}, CAMPUS.options)
    assert _run(view, facts=narrowed) == south
    assert _run(_view([own], [_entry(own, "a")]), facts=CAMPUS) == south


def test_safeguard_never_contradicts_the_visible_part_of_the_record() -> None:
    a, c, secret = _item(), _item(), _item()
    entries = [_entry(a, "a"), _entry(c, "c", scope=NORTH)]
    open_ = _run(_view([a, c], entries), facts=CAMPUS)
    assert open_.basis and [o.services for o in open_.basis.outcomes] == [["a", "c"], ["a"]]
    for scope in ({}, {"campus": "Sul"}):
        hidden = [_entry(secret, "b", scope=scope)]
        assert _is_neutral(_run(_view([a, c], entries, [secret], hidden), facts=CAMPUS))


@pytest.mark.parametrize("status", ["documented", "unverified"])
def test_restricted_entry_counts_as_a_restricted_provision_to_verify(status: str) -> None:
    own, secret = _item(), _item()
    for hidden, entry_status in (
        (secret, status),
        (secret.model_copy(update={"evidence_status": "unverified"}), "documented"),
    ):
        entry = _entry(hidden, "b", status=entry_status)
        assert _is_neutral(_run(_view([own], [_entry(own, "a")], [hidden], [entry])))
        # O mesmo serviço, outro assunto ou outra intervenção não alteram a conclusão.
        for harmless in (
            {"service_id": "a"},
            {"matter": "x"},
            {"intervention_kind": "determination"},
        ):
            entry = _entry(hidden, "b", **({"status": entry_status} | harmless))
            record = _run(_view([own], [_entry(own, "a")], [hidden], [entry]))
            assert _summary(record) == ("documented_one_service", ["a"], "single", "settled")


def test_evaluate_applies_the_same_safeguard_and_keeps_the_visible_rule() -> None:
    """Alteração autorizada à regra do Momento 8: só para entradas restritas."""
    own, other = _item(), _item()
    rows = [_entry(own, "a"), _entry(other, "b", status="unverified")]
    student = _view([own], rows[:1], [other], rows[1:])
    found = assess(student.configuration, _query("act"), (), student.active).competence
    assert (found.status, found.reason) == ("not_documented", "missing_proof")
    assert found.services == [] and found.proofs == []
    # Quem vê a entrada mantém o resultado do Momento 8. O diagnóstico assinala a dúvida.
    staff = _view([own, other], rows)
    found = assess(staff.configuration, _query("act"), (), staff.active).competence
    assert (found.status, found.services) == ("documented_one_service", ["a"])
    assert _summary(_run(staff))[::3] == OPEN


def test_open_interpretations_never_support_a_single_service() -> None:
    own, other = _item(), _item()
    two = KnownFacts(PHASE, options={REQUEST_MEANING: ["i1", "i2"]})
    record = _run(_view([own], [_entry(own, "a")]), facts=two)
    assert _summary(record) == ("not_documented", [], "single", "open")
    assert _gaps(record) == [("missing_fact", REQUEST_MEANING, True)]
    assert record.basis and record.basis.outcomes == []
    several = _run(_view([own, other], [_entry(own, "a"), _entry(other, "b")]), facts=two)
    assert several.status == "not_documented"
    one = KnownFacts(PHASE, options={REQUEST_MEANING: ["i1"]})
    assert _run(_view([own], [_entry(own, "a")]), facts=one).status == "documented_one_service"
    nothing = diagnose_competence(_view([own], []), DAY, "enrollment", [], two)
    assert nothing.status == "not_applicable"


def _linked(
    kind: Any, source: PublishedProvision, target: PublishedProvision, **fields: Any
) -> Relation:
    link = Relation(
        relation_type=kind,
        from_provision=source.id,
        to_provision=target.id,
        stated_in=source.id,
        status="unverified",
    )
    return link.model_copy(update=fields)


DOCUMENTED = {"status": "documented", "effective_from": DAY}
OPEN, SINGLE = ("not_documented", "open"), ("documented_one_service", "settled")


@pytest.mark.parametrize(
    ("kind", "fields", "expected"),
    [
        ("replaces", {}, OPEN),
        ("replaces", {"status": "documented"}, OPEN),
        ("replaces", DOCUMENTED, ("not_documented", "open")),
        ("amends", {}, OPEN),
        ("amends", DOCUMENTED, OPEN),
        # Uma remissão não altera a norma. Só a precedência que declare o faz.
        ("refers_to", {}, SINGLE),
        ("refers_to", DOCUMENTED, SINGLE),
        ("refers_to", {"prevails": "source"}, OPEN),
        ("refers_to", DOCUMENTED | {"prevails": "source"}, OPEN),
        ("refers_to", DOCUMENTED | {"prevails": "target"}, SINGLE),
        # Ainda não produziu efeitos.
        ("replaces", {"effective_from": DAY + timedelta(days=1)}, SINGLE),
        ("amends", DOCUMENTED | {"effective_from": DAY + timedelta(days=1)}, SINGLE),
    ],
)
def test_visible_relation_over_the_proof(kind: str, fields: dict, expected: tuple) -> None:
    own, change, other = _item(), _item(), _item(scope={"phase": "1"})
    if "prevails" in fields:
        fields = fields | {"prevails": {"source": change, "target": own}[fields["prevails"]].id}
    record = _run(_related([own, change], _linked(kind, change, own, **fields)))
    assert _summary(record)[::3] == expected
    if expected == OPEN and not (kind == "replaces" and fields == DOCUMENTED):
        assert _gaps(record) == [("unverified_proof", "a", True)]
    # Sem efeito sobre outra disposição, nem quando a alteração é de outro caso.
    elsewhere = _run(_related([own, change, other], _linked(kind, change, other)))
    assert _summary(elsewhere)[::3] == SINGLE
    if kind != "replaces" and "prevails" not in fields:
        alien = _run(_related([own, other], _linked(kind, other, own, **fields)))
        assert _summary(alien)[::3] == SINGLE


def _related(items: list[PublishedProvision], link: Relation) -> AuthorizedView:
    view = _view(items, [_entry(items[0], "a")])
    view.configuration.relations = [link]
    view.active.relations = [link]
    return view


def test_relation_that_depends_on_a_missing_fact_names_it() -> None:
    own, change = _item(), _item(scope=NORTH)
    view = _related([own, change], _linked("amends", change, own, **DOCUMENTED))
    record = _run(view, facts=CAMPUS)
    assert _summary(record)[::3] == OPEN
    assert ("missing_fact", "campus", True) in _gaps(record)
    south = _run(view, facts=KnownFacts(PHASE | {"campus": "Sul"}, options=CAMPUS.options))
    assert _summary(south)[::3] == SINGLE


def test_law_without_start_keeps_the_approved_exception() -> None:
    law = _item().instrument.model_copy(update={"instrument_type": "law"})
    source, change = _item(instrument=law, evidence_status="unverified"), _item()
    alone = _run(_view([source], [_entry(source, "a")])).basis
    assert alone and alone.reservations == [source.id]
    # Uma alteração visível dessa lei já não é a falta de data que a exceção cobre.
    record = _run(_related([source, change], _linked("amends", change, source, **DOCUMENTED)))
    assert _summary(record)[::3] == OPEN


def test_too_many_configured_options_leave_the_conclusion_open() -> None:
    own = _item()
    facts = KnownFacts(PHASE, options={f"fact{n}": ["x", "y"] for n in range(9)})
    assert _is_neutral(_run(_view([own], [_entry(own, "a")]), facts=facts))


def _check_coherence(record: CompetenceRecord) -> None:
    """O valor, a distribuição, a cobertura e os resultados não se contradizem."""
    basis = record.basis
    assert basis
    covered = [set(c.services) for c in basis.coverage]
    whole = set.intersection(*covered) if covered else set()
    decisive = [g for g in basis.gaps if g.decisive]
    if record.status == "documented_one_service":
        assert basis.conclusion == "settled" and basis.distribution == "single"
        assert set(record.services) == whole and decisive == [] and basis.outcomes == []
    elif record.status == "documented_several_services":
        assert basis.distribution in ("split", "tied")
        assert (basis.conclusion == "settled") == (decisive == [])
    else:
        assert record.services == [] and basis.conclusion == "open" and decisive
    if basis.distribution == "undetermined":
        assert basis.coverage == basis.outcomes == basis.reservations == []
        assert [g.kind for g in basis.gaps] == ["undetermined"]
    doubted = any(g.kind == "unverified_proof" and g.decisive for g in decisive)
    for found in basis.outcomes:
        if found.status == "not_documented":
            # A própria base explica o que falta.
            assert doubted or basis.distribution in ("none", "partial", "single")


def test_base_shows_the_proofs_that_support_the_value() -> None:
    """Uma prova só fica em dúvida no Sul. Aí, a do Sul sustenta o mesmo serviço."""
    general, south = _item(), _item(scope={"campus": "Sul"})
    view = _view([general, south], [_entry(general, "a"), _entry(south, "a")])
    link = _linked("amends", south, general, **DOCUMENTED)
    view.configuration.relations = view.active.relations = [link]
    record = _run(view, facts=CAMPUS)
    assert _summary(record) == ("documented_one_service", ["a"], "single", "settled")
    assert record.basis
    [covered] = record.basis.coverage
    assert covered.services == ["a"] and set(covered.proofs) == {general.id, south.id}
    assert _gaps(record) == [("missing_fact", "campus", False), ("unverified_proof", "a", False)]


def test_base_of_several_services_matches_the_value() -> None:
    general, south, other = _item(), _item(scope={"campus": "Sul"}), _item()
    link = _linked("amends", south, general)
    view = _view(
        [general, south, other],
        [
            _entry(general, "b", "determination"),
            _entry(south, "b", "determination"),
            _entry(other, "a"),
        ],
    )
    view.configuration.relations = view.active.relations = [link]
    record = _run(view, *KINDS, facts=CAMPUS)
    assert _summary(record) == ("documented_several_services", ["a", "b"], "split", "settled")
    assert record.basis and [c.services for c in record.basis.coverage] == [["a"], ["b"]]

    # Uma dúvida que pode mudar o valor não esvazia a base: fica em aberto, com as provas.
    entries = [
        _entry(general, "a", scope=NORTH),
        _entry(south, "a"),
        _entry(general, "b"),
        _entry(other, "c", status="unverified"),
    ]
    record = _run(_view([general, south, other], entries), facts=CAMPUS)
    assert _summary(record) == ("documented_several_services", ["a", "b"], "tied", "open")
    assert record.basis and [c.services for c in record.basis.coverage] == [["a", "b"]]


SOUTH = {"campus": "Sul"}


def _swapped(a: PublishedProvision, b: PublishedProvision) -> list[Competency]:
    """No Norte, A pratica o ato e B decide. No Sul, é ao contrário."""
    return [
        _entry(a, "a", scope=NORTH),
        _entry(b, "b", "determination", scope=NORTH),
        _entry(b, "b", scope=SOUTH),
        _entry(a, "a", "determination", scope=SOUTH),
    ]


def _covered(record: CompetenceRecord) -> dict[str, list[str]]:
    assert record.basis
    return {row.intervention: row.services for row in record.basis.coverage}


@pytest.mark.parametrize("fact", ["campus", "applicant_profile"])
def test_coverage_that_depends_on_a_missing_fact_stays_open(fact: str) -> None:
    a, b = _item(), _item()
    entries = [
        entry.model_copy(update={"scope": {fact: entry.scope["campus"]}})
        for entry in _swapped(a, b)
    ]
    view, options = _view([a, b], entries), {fact: ["Norte", "Sul"]}
    record = _run(view, *KINDS, facts=KnownFacts(PHASE, options=options))
    assert _summary(record) == ("documented_several_services", ["a", "b"], "split", "open")
    assert _gaps(record) == [("missing_fact", fact, True)]
    # Nenhuma repartição vale para as duas respostas: não se indica nenhuma.
    assert _covered(record) == {} and record.basis
    assert [(o.replies, o.status, o.services) for o in record.basis.outcomes] == [
        ({fact: value}, "documented_several_services", ["a", "b"]) for value in ("Norte", "Sul")
    ]
    for value, expected in (
        ("Norte", {"act": ["a"], "determination": ["b"]}),
        ("Sul", {"act": ["b"], "determination": ["a"]}),
    ):
        known = _run(view, *KINDS, facts=KnownFacts(PHASE | {fact: value}, options=options))
        assert _summary(known) == ("documented_several_services", ["a", "b"], "split", "settled")
        assert _covered(known) == expected and _gaps(known) == []


def test_equal_coverage_in_every_reply_stays_settled() -> None:
    a, b, other = _item(), _item(), _item()
    split = [_entry(a, "a", scope=NORTH), _entry(other, "a", scope=SOUTH)]
    split += [_entry(b, "b", "determination")]
    tied = [
        _entry(p, s, k, scope=c)
        for p, s in ((a, "a"), (b, "b"))
        for k in KINDS
        for c in (NORTH, SOUTH)
    ]
    both = ["a", "b"]
    for entries, distribution, expected in (
        (split, "split", {"act": ["a"], "determination": ["b"]}),
        (tied, "tied", {"act": both, "determination": both}),
    ):
        record = _run(_view([a, b, other], entries), *KINDS, facts=CAMPUS)
        assert _summary(record) == ("documented_several_services", both, distribution, "settled")
        assert _gaps(record) == [("missing_fact", "campus", False)]
        assert _covered(record) == expected
    # As provas de cada campus sustentam a mesma repartição.
    record = _run(_view([a, b, other], split), *KINDS, facts=CAMPUS)
    assert record.basis and set(record.basis.coverage[0].proofs) == {a.id, other.id}


@pytest.mark.parametrize("order", [["Norte", "Sul"], ["Sul", "Norte"]])
def test_only_the_coverage_common_to_every_reply_is_shown(order: list[str]) -> None:
    """Repartida no Norte e em empate no Sul: o empate não vale para as duas respostas."""
    a, b = _item(), _item()
    entries = [
        _entry(a, "a"),
        _entry(b, "b", "determination"),
        _entry(a, "a", "determination", scope=SOUTH),
        _entry(b, "b", scope=SOUTH),
    ]
    facts = KnownFacts(PHASE, options={"campus": order})
    record = _run(_view([a, b], entries), *KINDS, facts=facts)
    assert _summary(record) == ("documented_several_services", ["a", "b"], "split", "open")
    assert _covered(record) == {"act": ["a"], "determination": ["b"]}
    assert _gaps(record) == [("missing_fact", "campus", True)]


def test_unverified_proof_that_changes_the_coverage_is_decisive() -> None:
    a, b, doubtful = _item(), _item(), _item()
    kinds = (*KINDS, "resolve_uncertainty")
    entries = [_entry(a, "a"), _entry(b, "b", "determination")]
    entries += [_entry(b, "b", "resolve_uncertainty")]
    extra = _entry(doubtful, "a", "determination", status="unverified")
    record = _run(_view([a, b, doubtful], [*entries, extra]), *kinds)
    assert _summary(record) == ("documented_several_services", ["a", "b"], "split", "open")
    assert _gaps(record) == [("unverified_proof", "a", True)]
    # A prova por verificar não consta da cobertura.
    assert _covered(record) == {"act": ["a"], "determination": ["b"], "resolve_uncertainty": ["b"]}
    # Uma que não muda a repartição não é decisiva.
    extra = _entry(doubtful, "a", status="unverified")
    record = _run(_view([a, b, doubtful], [*entries, extra]), *kinds)
    assert _summary(record)[3] == "settled"
    assert _gaps(record) == [("unverified_proof", "a", False)]


@pytest.mark.parametrize("status", ["documented", "unverified"])
def test_restricted_proof_that_only_changes_the_coverage_is_not_disclosed(status: str) -> None:
    """O registo é igual ao que o requerente teria sem a prova restrita."""
    a, b, secret = _item(), _item(), _item()
    kinds = (*KINDS, "resolve_uncertainty")
    settled = [_entry(a, "a"), _entry(b, "b", "determination")]
    settled += [_entry(b, "b", "resolve_uncertainty")]
    third = [_entry(a, "a", "resolve_uncertainty")]
    for entries in (settled, [*_swapped(a, b), *third]):
        alone = _run(_view([a, b], entries), *kinds, facts=CAMPUS)
        assert alone.status == "documented_several_services"
        for service, kind, scope in product(("a", "b"), kinds, ({}, NORTH, SOUTH)):
            extra = _entry(secret, service, kind, status=status, scope=scope)
            record = _run(_view([a, b], entries, [secret], [extra]), *kinds, facts=CAMPUS)
            assert record == alone
            assert str(secret.id) not in record.model_dump_json()
    # Quem vê a prova restrita recebe a repartição completa.
    extra = _entry(secret, "a", "determination")
    staff = _run(_view([a, b, secret], [*settled, extra]), *kinds, facts=CAMPUS)
    assert _covered(staff)["determination"] == ["a", "b"]


def test_no_restricted_proof_leaves_an_unfounded_single_service() -> None:
    """Dois serviços e dois tipos, cada prova em seis estados visíveis ou restritos: 1 296.

    Quem não vê tudo só pode ler um serviço único se quem vê tudo ler o mesmo. De resto,
    o seu registo é igual ao que receberia se nada lhe estivesse vedado, ou é neutro.
    """
    options: list[tuple[bool, str, dict] | None] = [
        None,
        (True, "documented", {}),
        (True, "documented", NORTH),
        (False, "documented", {}),
        (False, "documented", NORTH),
        (False, "unverified", {}),
    ]
    sources, slots = [_item() for _ in range(4)], list(product(("a", "b"), KINDS))
    single = 0
    for chosen in product(options, repeat=4):
        shown: list[tuple[PublishedProvision, Competency]] = []
        hidden: list[tuple[PublishedProvision, Competency]] = []
        for source, (code, kind), state in zip(sources, slots, chosen, strict=True):
            if state:
                entry = _entry(source, code, kind, status=state[1], scope=state[2])
                (shown if state[0] else hidden).append((source, entry))
        seen, rows = [p for p, _ in shown], [e for _, e in shown]
        secret, others = [p for p, _ in hidden], [e for _, e in hidden]
        record = _run(_view(seen, rows, secret, others), *KINDS, facts=CAMPUS)
        assert _is_neutral(record) or record == _run(_view(seen, rows), *KINDS, facts=CAMPUS)
        full = _run(_view([*seen, *secret], [*rows, *others]), *KINDS, facts=CAMPUS)
        if record.status == "documented_one_service":
            single += 1
            assert (full.status, full.services) == (record.status, record.services), chosen
    assert single == 22


def test_relations_facts_and_doubts_never_leave_an_unfounded_single_service() -> None:
    """A provado; outra prova em nove estados; uma relação, visível ou não, em 65: 425 casos.

    Regista uma limitação conhecida, a decidir antes de ativar POL-02. A salvaguarda do
    Momento 8 não conta três relações restritas sem efeito demonstrado: a substituição por
    verificar ou sem data e a precedência por verificar. Quem as vê recebe a dúvida.
    """
    a, b, change = _item(), _item(), _item()
    proofs = [None, *product((True, False), ("documented", "unverified"), ({}, NORTH))]
    kinds: list[tuple[str, dict]] = [("replaces", {}), ("amends", {}), ("refers_to", {})]
    kinds += [("refers_to", {"prevails": change.id})]
    links = [None] + [
        (visible, _linked(kind, change, target, **fields, **state))
        for visible in (True, False)
        for kind, fields in kinds
        for target in (a, b)
        for state in (
            {},
            {"status": "documented"},
            DOCUMENTED,
            DOCUMENTED | {"effective_from": DAY + timedelta(days=1)},
        )
    ]
    exceptions, single, unfounded, total = set(), 0, 0, 0
    for proof, linked in product(proofs, links):
        seen, rows = [a], [_entry(a, "a")]
        secret: list[PublishedProvision] = []
        others: list[Competency] = []
        if proof:
            entry = _entry(b, "b", status=proof[1], scope=proof[2])
            (seen if proof[0] else secret).append(b)
            (rows if proof[0] else others).append(entry)
        elif linked and linked[1].to_provision == b.id:
            continue
        if linked and linked[1].to_provision == b.id and proof and not proof[0]:
            continue  # quem não vê B também não vê a relação
        if linked:
            (seen if linked[0] else secret).append(change)
        view = _view(seen, rows, secret, others)
        full = _view([*seen, *secret], [*rows, *others])
        if linked:
            full.configuration.relations = [linked[1]]
            for config in (full.active, view.active):
                config.relations = [linked[1]]
            (view.configuration.relations if linked[0] else view.withheld).append(linked[1])
        record, reference = _run(view, facts=CAMPUS), _run(full, facts=CAMPUS)
        total += 1
        if record.status == "documented_one_service":
            single += 1
            if (reference.status, reference.services) != (record.status, record.services):
                assert linked
                unfounded += 1
                restricted, link = not linked[0], linked[1]
                exceptions.add((restricted, link.relation_type, link.status, bool(link.prevails)))
                assert link.effective_from is None
    assert (total, single, unfounded) == (425, 23, 3)
    assert exceptions == {
        (True, "replaces", "unverified", False),
        (True, "replaces", "documented", False),
        (True, "refers_to", "unverified", True),
    }
