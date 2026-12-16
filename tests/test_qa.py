"""Difetti trovati con il QA del 2026-12-08."""

import zipfile
from pathlib import Path

import docx
import openpyxl
import pytest
from fixtures.genera_epub import page, write_epub

from mdma import cli
from mdma.core.convert import convert_file
from mdma.core.errors import InvalidOptionError, UnsupportedFormatError
from mdma.core.options import Options, parse_tokens

FIXTURES = Path(__file__).parent / "fixtures"


def body(path):
    return path.read_text(encoding="utf-8").split("---\n\n", 1)[1]


# QA-1: barre dentro le tabelle


def test_barra_in_una_cella_di_word(tmp_path):
    document = docx.Document()
    table = document.add_table(rows=2, cols=2)
    for r, row in enumerate([["Voce", "a|b"], ["x | y", "1"]]):
        for c, value in enumerate(row):
            table.cell(r, c).text = value
    source = tmp_path / "t.docx"
    document.save(source)

    assert body(convert_file(source)) == "| Voce | a\\|b |\n| --- | --- |\n| x \\| y | 1 |\n"


def test_barra_in_una_cella_di_epub(tmp_path):
    table = "<table><tr><th>Voce</th><th>V</th></tr><tr><td><b>x|y</b></td><td>1</td></tr></table>"
    source = tmp_path / "t.epub"
    write_epub(source, "t", "it", [("a.xhtml", page("a", table))], [])

    assert "| **x\\|y** | 1 |" in body(convert_file(source))


# QA-2: formule senza risultato salvato


def formulas(path, cached_empty=False):
    workbook = openpyxl.Workbook()
    sheet = workbook.active
    sheet.title = "Conti"
    sheet.append(["q", "p", "totale"])
    sheet.append([2, 3, "=A2*B2"])
    workbook.save(path)
    if not cached_empty:
        return
    # Come Excel quando una formula dà una stringa vuota: tipo «str» e valore vuoto.
    with zipfile.ZipFile(path) as archive:
        parts = {name: archive.read(name) for name in archive.namelist()}
    name = "xl/worksheets/sheet1.xml"
    changed = parts[name].replace(b'<c r="C2">', b'<c r="C2" t="str">')
    assert changed != parts[name]
    parts[name] = changed
    with zipfile.ZipFile(path, "w") as archive:
        for part, data in parts.items():
            archive.writestr(part, data)


def test_formula_senza_valore_si_vede_e_avvisa(tmp_path):
    source = tmp_path / "f.xlsx"
    formulas(source)
    warnings = []

    text = body(convert_file(source, on_warning=warnings.append))

    assert "| 2 | 3 | =A2*B2 |" in text
    assert len(warnings) == 1 and "«Conti»" in warnings[0] and "1 formula" in warnings[0]


def test_formula_che_da_una_stringa_vuota_resta_vuota(tmp_path):
    source = tmp_path / "f.xlsx"
    formulas(source, cached_empty=True)
    warnings = []

    text = body(convert_file(source, on_warning=warnings.append))

    assert "=A2" not in text and warnings == []


# QA-3: campo token vuoto


@pytest.mark.parametrize("text", ["", "   "])
def test_limite_di_token_vuoto_e_un_errore(text):
    with pytest.raises(InvalidOptionError, match="token"):
        parse_tokens(text)


def test_token_vuoto_dalla_riga_di_comando(tmp_path, capsys):
    assert cli.main([str(FIXTURES / "it.docx"), "-o", str(tmp_path), "--token", ""]) == 1
    assert "token" in capsys.readouterr().err


# QA-4: opzioni dei PDF su altri formati


def test_avvisa_se_l_opzione_delle_pagine_non_vale(tmp_path):
    warnings = []

    convert_file(
        FIXTURES / "it.docx",
        output_dir=tmp_path,
        options=Options(pages="7"),
        on_warning=warnings.append,
    )

    assert len(warnings) == 1 and "solo per i PDF" in warnings[0]


@pytest.mark.parametrize("options", [Options(ocr="force"), Options(ocr="off")])
def test_l_opzione_ocr_vale_anche_per_le_immagini_dei_documenti(tmp_path, options):
    warnings = []

    convert_file(
        FIXTURES / "it.docx", output_dir=tmp_path, options=options, on_warning=warnings.append
    )

    assert warnings == []


@pytest.mark.parametrize(
    ("name", "options"), [("it.docx", Options()), ("it.pdf", Options(pages="1", ocr="off"))]
)
def test_nessun_avviso_inutile(tmp_path, name, options):
    warnings = []

    convert_file(FIXTURES / name, output_dir=tmp_path, options=options, on_warning=warnings.append)

    assert warnings == []


# QA-7: messaggi


@pytest.mark.parametrize(
    ("args", "expected"),
    [
        (["--boh"], "Opzione sconosciuta: --boh"),
        (["a.txt", "b.txt"], "un solo file alla volta"),
        ([], "Manca il file da convertire"),
        (["a.txt", "-o"], "L'opzione -o vuole un valore"),
    ],
)
def test_errori_del_comando_in_italiano(args, expected, capsys):
    assert cli.main(args) == 2

    err = capsys.readouterr().err
    assert expected in err
    assert not any(word in err for word in ("No such", "Got unexpected", "Missing", "requires"))


@pytest.mark.parametrize("old", ["doc", "xls", "ppt"])
def test_vecchi_formati_di_office(tmp_path, old):
    source = tmp_path / f"vecchio.{old}"
    source.write_bytes(b"x")

    with pytest.raises(UnsupportedFormatError, match=f"salvalo come .{old}x"):
        convert_file(source)


@pytest.mark.parametrize("link", ["www.vimeo.com/1", "https://vimeo.com/1"])
def test_link_di_altri_siti(link):
    with pytest.raises(UnsupportedFormatError, match="solo i video di YouTube"):
        convert_file(link)


@pytest.mark.parametrize(
    "link",
    ["https://www.youtube.com/playlist?list=PL1", "youtube.com/@canale", "https://youtu.be/"],
)
def test_link_di_youtube_che_non_e_un_video(link):
    with pytest.raises(UnsupportedFormatError, match="non porta a un singolo video"):
        convert_file(link)


def test_stesso_messaggio_dalla_pagina_web(tmp_path):
    from fastapi.testclient import TestClient
    from test_web import BASE, HEADERS

    from mdma.web.jobs import JobManager
    from mdma.web.server import create_app

    manager = JobManager(tmp_path / "lavoro")
    with TestClient(create_app(manager), base_url=BASE, headers=HEADERS) as client:
        response = client.post(
            "/api/youtube", params={"url": "https://www.youtube.com/playlist?list=PL1"}
        )

    assert response.status_code == 422
    assert "non porta a un singolo video" in response.json()["detail"]
