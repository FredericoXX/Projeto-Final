"""Títulos não confiáveis no material de anotação (dados fictícios).

O cabeçalho de cada documento usa o mesmo escape do material de revisão das
mensagens: um título não pode acrescentar secções nem HTML ativo.
"""

from markdown_it import MarkdownIt

from app.evaluation.policy_v1.annotation_material import _markdown

HOSTILE = "Regulamento\n\n## Documento FALSO\n<img src=x onerror=alert(1)>"


def _material(title: str) -> dict:
    return {
        "case": {
            "case_id": "caso-1",
            "query": "Pedido fictício",
            "reference_date": "2026-01-01",
            "requester_role": "student",
            "language": "pt",
            "official_only": True,
            "family": "F01",
            "source_kind": "synthetic",
            "expected_snapshot_id": "snapshot",
        },
        "admissible_corpus": {
            "corpus_digest": "digest",
            "documents": [
                {
                    "title": title,
                    "document_id": "documento",
                    "document_version_id": "versao",
                    "version_number": 1,
                    "official_source": True,
                    "valid_from": None,
                    "valid_until": None,
                    "chunks": [],
                }
            ],
        },
    }


def test_a_hostile_title_stays_inside_its_heading() -> None:
    tokens = MarkdownIt("commonmark", {"html": True}).parse(_markdown(_material(HOSTILE)))
    assert [t.tag for t in tokens if t.type == "heading_open"] == ["h1", "h2"]
    inline = [child.type for t in tokens for child in t.children or []]
    assert not any(t.type == "html_block" for t in tokens)
    assert "html_inline" not in inline


def test_an_ordinary_title_is_unchanged() -> None:
    title = "Regulamento de Propinas 2026/2027"
    assert f"## {title}\n" in _markdown(_material(title))
