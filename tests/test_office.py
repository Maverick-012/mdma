from pathlib import Path

import docx
import openpyxl
import pptx
import pytest
from docx.oxml import OxmlElement
from docx.oxml.ns import qn
from fixtures.genera import LINK, TESTI
from PIL import Image

from mdma import cli
from mdma.core.convert import convert_file
from mdma.core.errors import CorruptFileError, EmptyFileError

FIXTURES = Path(__file__).parent / "fixtures"
LANGUAGES = sorted(TESTI)


def convert_body(source, tmp_path, **kwargs):
    """Il Markdown senza l'intestazione di metadati."""
    text = convert_file(source, output_dir=tmp_path, **kwargs).read_text(encoding="utf-8")
    return text.split("---\n\n", 1)[1]


@pytest.mark.parametrize("language", LANGUAGES)
def test_word(tmp_path, language):
    t = TESTI[language]
    header, row = t["tabella"]

    body = convert_body(FIXTURES / f"{language}.docx", tmp_path)

    assert body == (
        f"# {t['titolo']}\n\n"
        f"## {t['sezione']}\n\n"
        f"{t['prima']}**{t['grassetto']}**{t['dopo']}[{t['link']}]({LINK})\n\n"
        f"- {t['punti'][0]}\n- {t['punti'][1]}\n\n"
        f"1. {t['passi'][0]}\n2. {t['passi'][1]}\n\n"
        f"| {header[0]} | {header[1]} |\n| --- | --- |\n| {row[0]} | {row[1]} |\n"
    )


@pytest.mark.parametrize("language", LANGUAGES)
def test_powerpoint(tmp_path, language):
    t = TESTI[language]
    header, row = t["tabella"]

    body = convert_body(FIXTURES / f"{language}.pptx", tmp_path)

    assert body == (
        f"## Slide 1: {t['titolo']}\n\n"
        f"- {t['punti'][0]}\n  - {t['punti'][1]}\n\n"
        f"### Note del relatore\n\n{t['note']}\n\n"
        "## Slide 2\n\n"
        f"[{t['link']}]({LINK})\n\n"
        f"| {header[0]} | {header[1]} |\n| --- | --- |\n| {row[0]} | {row[1]} |\n\n"
    )


@pytest.mark.parametrize("language", LANGUAGES)
def test_excel(tmp_path, language):
    t = TESTI[language]
    header, row = t["tabella"]

    body = convert_body(FIXTURES / f"{language}.xlsx", tmp_path)

    assert body == (
        f"## {header[0]}\n\n"
        f"| {header[0]} | {header[1]} |\n| --- | --- |\n| {row[0]} | {row[1]} |\n\n"
        f"## {header[1]}\n\n"
        f"| {t['punti'][0]} | {t['punti'][1]} | {t['passi'][0]} |\n| --- | --- | --- |\n"
        "| 2026-03-05 | 25% | 3 |\n"
        "| a\\|b | riga 1<br>riga 2 | TRUE |\n\n"
        "## Vuoto\n\n(foglio vuoto)\n\n"
    )


def make_big_sheet(path, rows):
    workbook = openpyxl.Workbook(write_only=True)
    sheet = workbook.create_sheet("Dati")
    sheet.append(["n", "doppio"])
    for number in range(1, rows + 1):
        sheet.append([number, number * 2])
    workbook.save(path)


def test_foglio_grande_diviso_senza_perdere_righe(tmp_path):
    source = tmp_path / "grande.xlsx"
    make_big_sheet(source, 1201)
    warnings = []

    body = convert_body(source, tmp_path, on_warning=warnings.append)

    assert body.count("| n | doppio |") == 3
    assert "### Righe 1-500" in body
    assert "### Righe 501-1000" in body
    assert "### Righe 1001-1201" in body
    data = [line for line in body.splitlines() if line.startswith("| ") and line[2].isdigit()]
    assert len(data) == 1201
    assert data[-1] == "| 1201 | 2402 |"
    assert len(warnings) == 1
    assert "«Dati»" in warnings[0] and "1201" in warnings[0] and "3 tabelle" in warnings[0]
    assert warnings[0] in body


def test_foglio_di_500_righe_non_viene_diviso(tmp_path):
    source = tmp_path / "giusto.xlsx"
    make_big_sheet(source, 500)
    warnings = []

    body = convert_body(source, tmp_path, on_warning=warnings.append)

    assert "###" not in body
    assert warnings == []


def test_la_cli_mostra_l_avviso(tmp_path, capsys):
    source = tmp_path / "grande.xlsx"
    make_big_sheet(source, 501)

    assert cli.main([str(source)]) == 0
    assert "Avviso: Il foglio «Dati»" in capsys.readouterr().err


@pytest.mark.parametrize("extension", [".docx", ".pptx", ".xlsx"])
def test_office_danneggiato(tmp_path, extension):
    source = tmp_path / f"rotto{extension}"
    source.write_bytes(b"PK\x03\x04 non sono uno zip vero")

    with pytest.raises(CorruptFileError, match="danneggiato"):
        convert_file(source)

    assert list(tmp_path.iterdir()) == [source]


@pytest.mark.parametrize("extension", [".docx", ".pptx", ".xlsx"])
def test_office_protetto_da_password(tmp_path, extension):
    source = tmp_path / f"segreto{extension}"
    source.write_bytes(bytes.fromhex("d0cf11e0a1b11ae1") + b"\0" * 100)

    with pytest.raises(CorruptFileError, match="password"):
        convert_file(source)


def test_excel_senza_dati(tmp_path):
    source = tmp_path / "vuoto.xlsx"
    openpyxl.Workbook().save(source)

    with pytest.raises(EmptyFileError, match="vuoto"):
        convert_file(source)


def test_powerpoint_senza_slide(tmp_path):
    source = tmp_path / "vuoto.pptx"
    pptx.Presentation().save(source)

    with pytest.raises(EmptyFileError, match="vuoto"):
        convert_file(source)


def test_word_senza_testo(tmp_path):
    source = tmp_path / "vuoto.docx"
    docx.Document().save(source)

    with pytest.raises(EmptyFileError, match="vuoto"):
        convert_file(source)


def make_png(path):
    Image.new("RGB", (4, 4)).save(path)
    return str(path)


def test_word_immagini_e_collegamenti_interni(tmp_path):
    document = docx.Document()
    paragraph = document.add_paragraph("Vai al ")
    link = OxmlElement("w:hyperlink")
    link.set(qn("w:anchor"), "capitolo")
    run = OxmlElement("w:r")
    node = OxmlElement("w:t")
    node.text = "capitolo due"
    run.append(node)
    link.append(run)
    paragraph._p.append(link)
    picture = document.add_picture(make_png(tmp_path / "a.png"))
    picture._inline.docPr.set("descr", "Grafico delle età")
    source = tmp_path / "img.docx"
    document.save(source)

    body = convert_body(source, tmp_path)

    assert body == "Vai al capitolo due\n\n[Immagine: Grafico delle età]\n"


def test_powerpoint_immagine_con_testo_alternativo(tmp_path):
    presentation = pptx.Presentation()
    slide = presentation.slides.add_slide(presentation.slide_layouts[6])
    picture = slide.shapes.add_picture(make_png(tmp_path / "a.png"), 0, 0)
    picture._element.nvPicPr.cNvPr.set("descr", "Schéma général")
    source = tmp_path / "img.pptx"
    presentation.save(source)

    assert "[Immagine: Schéma général]" in convert_body(source, tmp_path)
