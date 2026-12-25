"""Valores dos factos: uma só grafia e cobertura dos âmbitos publicados. Sem I/O.

O diagnóstico só pode afirmar que nenhuma resposta altera a competência se conhecer
todas as respostas possíveis. Por isso, uma configuração com procedimentos tem de
enumerar cada valor que as suas disposições e os seus serviços usam no âmbito.
"""

from collections import defaultdict
from collections.abc import Iterable, Mapping, Sequence

from app.core.text_normalization import fold_value
from app.schemas.evidence import Competency, Procedure, PublishedProvision


class Spelling:
    """Reconduz cada valor à primeira grafia registada, sem criar equivalências."""

    def __init__(self) -> None:
        self._known: dict[str, dict[str, str]] = defaultdict(dict)
        self._listed: dict[str, set[str]] = {}

    def learn(self, code: str, values: Iterable[str]) -> None:
        for value in values:
            self._known[code].setdefault(fold_value(value), value)
            self._listed.setdefault(code, set()).add(fold_value(value))

    @classmethod
    def configured(cls, procedures: Sequence[Procedure]) -> "Spelling":
        spelling = cls()
        for procedure in procedures:
            for item in procedure.facts:
                spelling.learn(item.code, item.options)
        return spelling

    def lists(self, code: str, value: str) -> bool:
        """Se o valor consta das opções, ou se o facto não tem opções registadas."""
        return code not in self._listed or fold_value(value) in self._listed[code]

    def of(self, code: str, value: str) -> str:
        return self._known[code].setdefault(fold_value(value), value)


def uncovered(
    procedures: Sequence[Procedure],
    provisions: Sequence[PublishedProvision],
    services: Sequence[Competency],
) -> str | None:
    """Código do primeiro facto, ou assunto, que os procedimentos não cobrem.

    Um serviço é avaliado com os factos do procedimento do seu assunto. O âmbito da
    entrada e o da disposição que a prova têm, por isso, de constar de todos os
    procedimentos com esse assunto. As restantes disposições têm de constar de um.
    Sem procedimentos não há diagnóstico, e nada é exigido.
    """
    if not procedures:
        return None
    options = {p.code: {f.code: f.options for f in p.facts} for p in procedures}
    spelling: dict[tuple[str, str], str] = {}
    for facts in options.values():
        for code, values in facts.items():
            for value in values:
                if spelling.setdefault((code, fold_value(value)), value) != value:
                    return code
    matters = {fold_value(m): m for p in procedures for m in p.matters}
    if any(m != matters[fold_value(m)] for p in procedures for m in p.matters):
        return "matter"

    def gap(scope: Mapping[str, str], codes: Sequence[str], every: bool) -> str | None:
        rule = all if every else any
        for code, value in sorted(scope.items()):
            if not rule(value in options[name].get(code, []) for name in codes):
                return code
        return None

    items = {p.id: p for p in provisions}
    everywhere = [p.code for p in procedures]
    for item in provisions:
        if missing := gap(item.scope, everywhere, every=False):
            return missing
    for service in services:
        if matters.get(fold_value(service.matter), service.matter) != service.matter:
            return "matter"
        used = [p.code for p in procedures if service.matter in p.matters]
        source = items.get(service.source_provision) if service.source_provision else None
        for scope in (service.scope, source.scope if source else {}):
            if missing := gap(scope, used or everywhere, every=bool(used)):
                return missing
    return None
