"""Divisão assistida de texto extraído. As propostas carecem de revisão humana."""

import re
from bisect import bisect_right
from collections import Counter
from dataclasses import dataclass

from app.schemas.evidence import Division, InstrumentType, Proposal, ProvisionData, Span

_ARTICLE = re.compile(
    r'^(?P<quote>[«“"])?\s*Artigo\s+(?:n\.?\s*[º°o]\s*)?'
    r"(?P<number>\d+)\s*\.?\s*[º°o]?(?:\s*[-–‑]\s*(?P<letter>[A-Z])\b)?"
    r'(?=\s|$|[.:»”"])',
    re.I,
)
_INSTRUMENT = re.compile(
    r"(?:Decreto[- ]Lei|Lei|Regulamento)\s+(?:n\.?\s*[º°o]\s*)?\d+(?:/[\w-]+)+", re.I
)
_NOISE = re.compile(
    r"^(?:boletim oficial\b.*|(?:cabeçalho|rodapé|menu|navegação)\b.*|"
    r"(?:início|home)\s*[|>»].*|(?:pág(?:ina)?\.?\s*)?\d+(?:\s*(?:/|de)\s*\d+)?)$",
    re.I,
)
_YEAR = re.compile(r"\b(20\d{2})\s*[/–-]\s*(20\d{2})\b")
_PHASE = re.compile(
    r"\b(?:(?:\d+\s*\.?\s*[ªa]?|primeira|segunda|terceira|quarta)\s*(?:fase|época)"
    r"|(?:fase|época)\s*(?:extraordinária|complementar|especial|regular|\d+))\b",
    re.I,
)
_GROUP = re.compile(r"\b(efetivos?|efectivos?|selecionados?|seleccionados?|suplentes?)\b", re.I)
_ACTIVITY = re.compile(r"\b(matrículas?|inscriç(?:ão|ões)|candidaturas?|pagamentos?)\b", re.I)
_DATE = re.compile(
    r"\b\d{1,2}(?:[./-]\d{1,2}\b|\s+(?:de\s+)?(?:jan|fev|mar|abr|mai|jun|jul|ago|set|out|nov|dez))",
    re.I,
)


@dataclass(frozen=True)
class _Line:
    text: str
    span: Span
    page: int


def file_pages(text: str, spans: list[Span]) -> list[int]:
    breaks = [m.start() for m in re.finditer("\f", text)]
    pages: set[int] = set()
    for left, right in spans:
        pages.update(range(bisect_right(breaks, left) + 1, bisect_right(breaks, right - 1) + 2))
    return sorted(pages)


def _read(text: str, result: Division) -> list[_Line]:
    pages = text.split("\f")
    lines: list[_Line] = []
    edges: list[_Line] = []
    offset = 0
    for number, page in enumerate(pages, 1):
        current = []
        for m in re.finditer(r"[^\r\n]+", page):
            value = m[0].strip()
            if not value:
                continue
            start = offset + m.start() + len(m[0]) - len(m[0].lstrip())
            current.append(_Line(value, (start, start + len(value)), number))
        if len(current) > 2:
            edges.extend([current[0], current[-1]])
        lines.extend(current)
        offset += len(page) + 1
    repeated = Counter(line.text for line in edges)
    edge_set = set(edges)
    kept = []
    for line in lines:
        header = (
            line in edge_set
            and repeated[line.text] > 1
            and not (
                _ARTICLE.match(line.text)
                or _PHASE.search(line.text)
                or _GROUP.search(line.text)
                or _ACTIVITY.search(line.text)
                or _DATE.search(line.text)
            )
        )
        if header or _NOISE.fullmatch(line.text):
            result.excluded_spans.append(line.span)
        else:
            kept.append(line)
    return kept


def _proposal(lines: list[_Line], locator: str, kind: str, **values: object) -> Proposal:
    ordered = sorted(set(lines), key=lambda line: line.span)
    data = ProvisionData.model_validate(
        {
            "locator": locator,
            "kind": kind,
            "text": "\n".join(line.text for line in ordered),
            "source_span": [line.span for line in ordered],
            **values,
        }
    )
    return Proposal(data=data, file_pages=sorted({line.page for line in ordered}))


def _articles(lines: list[_Line], result: Division) -> None:
    block: list[_Line] = []
    locator = ""
    parent: str | None = None
    target: str | None = None
    close_quote: str | None = None

    def flush() -> None:
        if block:
            item = _proposal(block, locator, "article", target_instrument=target)
            item.introduced_by_locator = parent
            result.proposals.append(item)

    opening = ""
    for line in lines:
        if line.text in ("«", "“", '"') and locator and not parent:
            opening = line.text
            continue
        match = _ARTICLE.match(line.text)
        # Uma mera referência no corpo ou um título citado isoladamente não abre artigo.
        if match and line.text[match.end() :].lstrip().startswith(("»", "”", '"')):
            match = None
        if match and re.match(
            r"\s+(?:d[oa]s?|nos?|nas?|referido)\b", line.text[match.end() :], re.I
        ):
            match = None
        if match:
            flush()
            quote = match["quote"] or opening
            if quote and not parent and locator:
                parent = locator
                instruments = _INSTRUMENT.findall(" ".join(x.text for x in block))
                target = instruments[-1] if instruments else None
                close_quote = {"«": "»", "“": "”", '"': '"'}[quote]
                if target is None:
                    result.warnings.append("verify_target_instrument")
            suffix = f"-{match['letter'].upper()}" if match["letter"] else ""
            locator = f"Artigo {match['number']}.º{suffix}"
            block = []
        opening = ""
        if locator:
            block.append(line)
            if close_quote and re.search(re.escape(close_quote) + r"[.;]?\s*$", line.text):
                flush()
                block = []
                locator = ""
                parent = target = close_quote = None
    flush()
    if close_quote:
        result.warnings.append("unclosed_amendment")


def _group(value: str) -> str:
    return value.casefold().replace("ect", "et").replace("ecc", "ec").removesuffix("s") + "s"


def _calendar(lines: list[_Line], result: Division, document_title: str) -> None:
    title = _YEAR.search(document_title) or _YEAR.search(" ".join(line.text for line in lines[:5]))
    year = "/".join(title.groups()) if title else ""
    if not year:
        result.warnings.append("verify_academic_year")
    phase: _Line | None = None
    phase_name = activity_name = ""
    activity: _Line | None = None
    pending: list[tuple[str, _Line]] = []

    def reset() -> None:
        if pending:
            result.warnings.append("unpaired_calendar_groups")
            pending.clear()

    def collect(line: _Line) -> None:
        nonlocal phase, phase_name, activity, activity_name
        phase_match = _PHASE.search(line.text)
        if phase_match:
            reset()
            phase = line
            phase_name = phase_match[0].casefold()
            activity_name = ""
            activity = None
        if not phase:
            return
        activity_match = _ACTIVITY.search(line.text)
        if activity_match:
            if activity and activity_match[0].casefold() != activity_name:
                reset()
            activity = line
            activity_name = activity_match[0].casefold()
        pending.extend((_group(m[0]), line) for m in _GROUP.finditer(line.text))
        if not pending or not _DATE.search(line.text):
            return
        # Um grupo por célula de datas. Uma tabela ambígua fica para revisão.
        group, group_line = pending.pop(0)
        fields = {"phase": phase_name, "group": group}
        if year:
            fields["academic_year"] = year
        selected = [phase, group_line, line]
        if activity:
            fields["procedure"] = activity_name
            selected.append(activity)
        else:
            result.warnings.append("verify_calendar_activity")
        locator = ", ".join([phase_name, fields.get("procedure", "atividade"), group])
        result.proposals.append(_proposal(selected, locator, "calendar_row", scope=fields))

    for raw in lines:
        # As tabelas extraídas usam uma barra entre células. Conservar os offsets de cada uma.
        for cell in re.finditer(r"[^|\t]+", raw.text):
            value = cell[0].strip()
            if not value:
                continue
            start = raw.span[0] + cell.start() + len(cell[0]) - len(cell[0].lstrip())
            collect(_Line(value, (start, start + len(value)), raw.page))
    reset()


def _notice(lines: list[_Line], result: Division) -> None:
    section: _Line | None = None
    group = ""
    block: list[_Line] = []

    def flush() -> None:
        if not block:
            return
        label = section.text[:200] if section else "Aviso"
        scope = {"group": group} if group else {}
        if group:
            label += ", " + group
        result.proposals.append(
            _proposal(([section] if section else []) + block, label, "notice_section", scope=scope)
        )

    for index, line in enumerate(lines):
        groups = list(_GROUP.finditer(line.text))
        if len(groups) > 1:
            result.warnings.append("verify_notice_groups")
        if len(groups) == 1:
            flush()
            block = []
            group = _group(groups[0][0])
        elif (
            index + 1 < len(lines)
            and (
                line.text.isupper()
                or re.match(r"^(?:\d+[.)]\s+|secção\b)", line.text, re.I)
                or line.text.endswith(":")
            )
            and not _DATE.search(line.text)
        ):
            flush()
            block = []
            group = ""
            section = line
            continue
        block.append(line)
    flush()


def divide(text: str, instrument_type: InstrumentType, *, title: str = "") -> Division:
    result = Division(proposals=[], excluded_spans=[], warnings=[])
    lines = _read(text, result)
    if instrument_type in ("law", "regulation"):
        _articles(lines, result)
    elif instrument_type == "calendar":
        _calendar(lines, result, title)
    else:
        _notice(lines, result)
    if not result.proposals:
        result.warnings.append("manual_entry_required")
    return result
