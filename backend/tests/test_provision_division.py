"""T1 a T4. Todos os textos são construídos para os testes."""

from app.services.provision_division import divide, file_pages


def test_t1_amending_articles_keep_parent_and_target() -> None:
    text = "\n".join(f"Artigo {n}.º\nExemplo {n}." for n in range(1, 5))
    text += "\nArtigo 5.º\nSão aditados à Lei n.º 69/X/2025 os seguintes artigos:\n«"
    text += "\n".join(
        f"Artigo 11. º-{letter}\nConsultar o Artigo 51º do diploma." for letter in "ABCDE"
    )
    text += "».\nArtigo 6º\nProdução de efeitos."
    result = divide(text, "law")
    outer = [x.data.locator for x in result.proposals if not x.introduced_by_locator]
    inner = [x for x in result.proposals if x.introduced_by_locator]
    assert outer == [f"Artigo {n}.º" for n in range(1, 7)]
    assert [x.data.locator for x in inner] == [f"Artigo 11.º-{letter}" for letter in "ABCDE"]
    assert all(
        x.introduced_by_locator == "Artigo 5.º" and x.data.target_instrument == "Lei n.º 69/X/2025"
        for x in inner
    )
    assert not result.warnings


def test_t2_one_article_across_pages() -> None:
    text = (
        "Cabeçalho\nArtigo 28.º-A\nUma condição\nRodapé\f"
        "Cabeçalho\ncontinua.\nArtigo 29.º\nOutro.\nRodapé"
    )
    result = divide(text, "law")
    first, second = result.proposals
    assert first.data.text == "Artigo 28.º-A\nUma condição\ncontinua."
    assert first.file_pages == [1, 2] == file_pages(text, first.data.source_span)
    assert first.data.text == "\n".join(text[a:b] for a, b in first.data.source_span)
    assert len(result.excluded_spans) == 4
    assert second.file_pages == [2]
    assert file_pages(text, [(0, len(text))]) == [1, 2]


def test_t3_regulation_with_twenty_articles_without_dates() -> None:
    text = "\f".join(f"Artigo {n}. º\nTexto sintético {n}." for n in range(1, 21))
    result = divide(text, "regulation")
    assert len(result.proposals) == 20
    assert all(item.data.start("regulation") is None for item in result.proposals)


def test_t4_calendar_groups_before_dates() -> None:
    text = "Calendário letivo 2026/2027\n"
    for phase in ("1.ª época", "2.ª época", "Época extraordinária", "Fase complementar"):
        text += f"{phase}\nMatrícula\nEfetivos\nSuplentes\n1 a 5 de setembro\n6 a 8 de setembro\n"
    rows = divide(text, "calendar").proposals
    assert len(rows) == 8
    assert len({r.data.scope["phase"] for r in rows}) == 4
    for row in rows:
        assert row.data.scope["academic_year"] == "2026/2027"
        assert row.data.scope["procedure"] == "matrícula"
        if row.data.scope["group"] == "efetivos":
            assert "1 a 5" in row.data.text and "6 a 8" not in row.data.text
        else:
            assert row.data.scope["group"] == "suplentes"
            assert "6 a 8" in row.data.text and "1 a 5" not in row.data.text


def test_notice_sections_and_navigation() -> None:
    result = divide(
        "Início | Apoio\nMATRÍCULAS\nEfetivos\nAté dia 4.\nSuplentes\nAté dia 5.", "notice"
    )
    first, second = result.proposals
    assert first.data.scope == {"group": "efetivos"}
    assert second.data.scope == {"group": "suplentes"}
    assert first.data.text == "MATRÍCULAS\nEfetivos\nAté dia 4."
    assert second.data.text == "MATRÍCULAS\nSuplentes\nAté dia 5."
    assert result.excluded_spans == [(0, 14)]


def test_two_calendar_cells_and_year_from_title() -> None:
    text = "2.ª época | Matrícula | Selecionados | Suplentes\n01/09 a 04/09 | 05/09 a 06/09"
    result = divide(text, "calendar", title="Ano letivo 2026/2027")
    first, second = result.proposals
    assert first.data.scope["academic_year"] == "2026/2027"
    assert "01/09" in first.data.text and "05/09" not in first.data.text
    assert "05/09" in second.data.text and "01/09" not in second.data.text
    assert not result.warnings


def test_separate_quote_and_line_wrapped_citation() -> None:
    text = (
        "Artigo 5.º\nAditamento à Lei 2/2025\n«\nArtigo 8.º-A\nConsultar o\n"
        "Artigo 51º da presente lei.\n»\nArtigo 6.º\nFim."
    )
    first, added, last = divide(text, "law").proposals
    assert added.introduced_by_locator == first.data.locator
    assert added.data.target_instrument == "Lei 2/2025"
    assert "Artigo 51º" in added.data.text
    assert last.introduced_by_locator is None
