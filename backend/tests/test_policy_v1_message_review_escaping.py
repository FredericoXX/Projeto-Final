"""Textos não confiáveis no material de revisão humana das mensagens (M7).

Títulos de documentos e contactos do catálogo não podem acrescentar secções ao
Markdown nem HTML ativo no visualizador do avaliador. A estrutura é verificada
sobre o Markdown **interpretado**, não só sobre o texto produzido. Dados fictícios.
"""

from dataclasses import replace

import pytest
from markdown_it import MarkdownIt

from app.decision.dimensions import ExcludedByValidity, TemporalDiagnostic
from app.evaluation.policy_v1.message_review import _inline, _packet_section, _service
from app.evaluation.policy_v1.packets import EvidencePacket
from tests.policy_v1_offline_support import _packet, specs

HOSTILE = (
    "Regulamento\n\n## Caso FALSO\n<img src=x onerror=alert(1)> "
    "[abrir](javascript:x) **aceite**"
)
ESCAPED = (
    r"Regulamento \#\# Caso FALSO &lt;img src=x onerror=alert(1)&gt; "
    r"\[abrir\](javascript:x) \*\*aceite\*\*"
)


#: Cada título tenta abrir ou fechar uma construção diferente.
STRUCTURAL_TITLES = [
    "# Secção falsa",
    "###### Secção falsa",
    "#",
    "Título com fecho ##",
    "- item",
    "+ item",
    "* item",
    "- - -",
    "---",
    "***",
    "___",
    "===",
    "1. item",
    "1) item",
    "2025. Regulamento",
    "007.",
    "> citação",
    "```",
    "~~~ texto",
    "    código",
    "\t# código",
    "\u00a0# espaço rígido",
    "\u3000- espaço ideográfico",
    "Título\n===",
    "Título\n---",
    "Título\n\n# Secção falsa",
    "a | b\n--- | ---\n1 | 2",
    "[ligação](https://example.test)",
    "![imagem](https://example.test/x.png)",
    "[ref]: https://example.test",
    "[x] tarefa",
    "<https://example.test>",
    "<script>alert(1)</script>",
    "<!-- comentário",
    "&lt;b&gt; &#35; &amp;",
    "**negrito** _ênfase_ __forte__ ~~riscado~~ `código`",
    "a*b*c a_b_c",
    "\\# barra \\",
    HOSTILE,
]


def _structure(markdown: str) -> tuple[list[str], list[str]]:
    """Tipos de todos os elementos interpretados e o texto de cada linha."""
    parser = MarkdownIt("commonmark", {"html": True}).enable(["table", "strikethrough"])
    kinds: list[str] = []
    texts: list[str] = []
    for token in parser.parse(markdown):
        kinds.append(f"{token.type}:{token.tag}")
        if token.type == "inline":
            children = token.children or []
            # Um texto pode vir partido em vários elementos de texto.
            kinds += [child.type for child in children if not child.type.startswith("text")]
            texts.append("".join(child.content for child in children))
    return kinds, texts


def _with_titles(title: str) -> EvidencePacket:
    packet = _packet(specs()[0], "p_e2e", 1, 0)
    excluded = ExcludedByValidity(
        document_id="00000000-0000-4000-8000-000000000001",
        document_title=title,
        valid_from=None,
        valid_until=None,
    )
    return replace(
        packet,
        passages=tuple(replace(passage, document_title=title) for passage in packet.passages),
        diagnostic=TemporalDiagnostic(excluded=(excluded,)),
    )


def test_a_hostile_title_stays_on_one_line_and_inert() -> None:
    packet = _with_titles(HOSTILE)
    lines = _packet_section(packet, ["P-e2e"])

    assert packet.passages
    for passage in packet.passages:
        assert f"##### {passage.evidence_id} — {ESCAPED}" in lines
    assert f"- {ESCAPED} (sem limite → sem limite)" in lines
    material = "\n".join(lines)
    assert "<img" not in material
    assert not any(line.startswith("## ") for line in material.split("\n"))


@pytest.mark.parametrize("title", STRUCTURAL_TITLES)
def test_a_title_never_changes_the_rendered_structure(title: str) -> None:
    """A estrutura é a de um título neutro e o avaliador lê o título original."""
    neutral, packet = _with_titles("NEUTRO"), _with_titles(title)
    neutral_kinds, neutral_texts = _structure("\n".join(_packet_section(neutral, ["P-e2e"])))
    kinds, texts = _structure("\n".join(_packet_section(packet, ["P-e2e"])))

    # O resumo do packet depende do título; a primeira linha apresenta-o.
    expected = [text.replace(neutral.digest[:12], packet.digest[:12]) for text in neutral_texts]
    shown = " ".join(title.split())
    assert kinds == neutral_kinds
    assert texts == [text.replace("NEUTRO", shown) for text in expected]


@pytest.mark.parametrize("value", STRUCTURAL_TITLES)
def test_service_details_never_change_the_rendered_structure(value: str) -> None:
    def line(text: str) -> str:
        service = {"service_id": "S1", "name": text, "email": text, "url": text}
        packet = replace(_packet(specs()[0], "p_e2e", 1, 0), catalog={"services": [service]})
        return f"- destino: {_service(packet, 'S1')}"

    neutral_kinds, neutral_texts = _structure(line("NEUTRO"))
    kinds, texts = _structure(line(value))

    assert kinds == neutral_kinds
    assert texts == [text.replace("NEUTRO", " ".join(value.split())) for text in neutral_texts]


def test_hostile_service_details_are_inert() -> None:
    catalog = {
        "services": [
            {
                "service_id": "S1",
                "name": "Serviço\n<script>x</script>",
                "email": "apoio_academico@example.test",
                "url": "https://example.test/a_b?x=1&y=<b>",
            }
        ]
    }
    packet = replace(_packet(specs()[0], "p_e2e", 1, 0), catalog=catalog)

    assert _service(packet, "S1") == (
        "`S1` — Serviço &lt;script&gt;x&lt;/script&gt; "
        "(apoio_academico@example.test, https://example.test/a_b?x=1&amp;y=&lt;b&gt;)"
    )


@pytest.mark.parametrize(
    "title",
    [
        "Regulamento Académico 2026",
        "Tabela de propinas (2025/2026) — art. 5.º, n.º 2",
        'Despacho "A" n.º 12-B: prazos, taxas e emolumentos',
        "calendario_escolar_2026.pdf",
        "5.º aditamento ao regulamento",
        "2025/2026 - Calendário",
    ],
)
def test_an_ordinary_title_is_unchanged(title: str) -> None:
    assert _inline(title) == title


@pytest.mark.parametrize(
    ("text", "expected"),
    [
        ("_ênfase_", r"\_ênfase\_"),
        ("`código` ~~x~~ a|b", r"\`código\` \~\~x\~\~ a\|b"),
        ("barra \\", "barra \\\\"),
        ("# Secção", r"\# Secção"),
        ("- item", r"\- item"),
        ("1. item", r"1\. item"),
        ("1) item", r"1\) item"),
        ("a &lt; b", "a &amp;lt; b"),
        ("linha\r\n\u2028\tseguinte", "linha seguinte"),
    ],
)
def test_markdown_and_html_characters_are_escaped(text: str, expected: str) -> None:
    assert _inline(text) == expected
