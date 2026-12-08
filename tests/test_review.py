"""I 16 problemi critici trovati con la revisione del 2026-12-08."""

import json
import os
import sys
from pathlib import Path

import docx
import openpyxl
import pptx
import pytest
from docx.oxml import parse_xml
from fixtures.genera_epub import page, write_epub
from fixtures.genera_pdf import book_page, write_pdf
from PIL import Image
from pptx.oxml import parse_xml as parse_pptx_xml
from pptx.oxml.ns import nsdecls

from mdma.core import cleaning
from mdma.core.cache import PageCache
from mdma.core.cleaning import remove_running_lines
from mdma.core.convert import convert_file
from mdma.core.errors import DestinationExistsError
from mdma.core.ocr import tesseract
from mdma.core.options import Options
from mdma.core.reflow import fix_spacing, join_lines

ROOT = Path(__file__).parent.parent
sys.path.append(str(ROOT))
import avvio  # noqa: E402

needs_tesseract = pytest.mark.skipif(
    not tesseract.TesseractEngine().is_available(), reason="Tesseract non installato"
)


def body(path):
    return path.read_text(encoding="utf-8").split("---\n\n", 1)[1]


def line(text):
    return {"k": "line", "t": text, "s": 11, "p": 0}


def texts(pages):
    return [[item["t"] for item in page] for page in pages]


# 1. righe con cifre cancellate come testate

AMOUNTS = (1520, 987, 43210, 5)


def test_le_righe_con_importi_diversi_restano():
    pages = [[line(f"Saldo finale del mese: {n} euro")] for n in AMOUNTS]

    assert remove_running_lines(pages) == pages


def test_un_numero_in_fondo_che_non_segue_le_pagine_resta():
    pages = [[line("Totale iscritti al corso"), line(str(n))] for n in (2500, 13, 870, 41)]

    kept = [item["t"] for part in remove_running_lines(pages) for item in part]

    assert all(number in kept for number in ("2500", "13", "870", "41"))


def test_testate_con_il_numero_di_pagina_si_tolgono_ancora():
    body_lines = [
        "La nebbia copre il porto",
        "Arrivano i pescatori",
        "Apre il mercato",
        "Cala la sera sul molo",
    ]
    pages = [
        [line(f"Manuale di navigazione - {40 + i}"), line(sentence), line(str(40 + i))]
        for i, sentence in enumerate(body_lines)
    ]

    assert texts(remove_running_lines(pages)) == [[sentence] for sentence in body_lines]


def test_estratti_conto_in_pdf(tmp_path):
    pages = [
        [
            ("text", 60, 780, 11, f"Estratto conto numero {month} della filiale centrale"),
            ("text", 60, 700, 11, f"Movimenti del periodo, scheda {'abcd'[month - 1]}."),
            ("text", 60, 400, 11, f"Saldo finale del mese: {amount} euro"),
        ]
        for month, amount in enumerate(AMOUNTS, start=1)
    ]
    write_pdf(tmp_path / "saldi.pdf", pages)

    text = body(convert_file(tmp_path / "saldi.pdf"))

    assert all(f"Saldo finale del mese: {amount} euro" in text for amount in AMOUNTS)


# 2. scansione con un piccolo testo sovrapposto


def scan_with_footer(path, image, footer="Scansionato con CamScanner"):
    import pypdfium2 as pdfium

    image.save(path.with_suffix(".base.pdf"), "PDF", resolution=150)
    write_pdf(path.with_suffix(".testo.pdf"), [[("text", 60, 20, 9, footer)]])
    document = pdfium.PdfDocument(path.with_suffix(".base.pdf"))
    first = document[0]
    overlay = pdfium.PdfDocument(path.with_suffix(".testo.pdf"))
    stamp = overlay.page_as_xobject(0, document).as_pageobject()
    first.insert_obj(stamp)
    first.gen_content()
    document.save(path)


@needs_tesseract
def test_scansione_con_timbro_di_testo_viene_letta(tmp_path):
    from fixtures.genera_pdf import LIBRI

    scan_with_footer(tmp_path / "s.pdf", book_page(LIBRI["it"], 2))

    text = body(convert_file(tmp_path / "s.pdf", options=Options(languages=("it",))))

    assert "finestre" in text


@needs_tesseract
def test_se_l_ocr_non_trova_nulla_resta_il_testo(tmp_path):
    scan_with_footer(tmp_path / "s.pdf", Image.new("L", (1240, 1754), 255))

    assert "CamScanner" in body(convert_file(tmp_path / "s.pdf"))


# 3. formati numerici di Excel


@pytest.mark.parametrize(
    ("value", "number_format", "expected"),
    [
        (12.5, '0.0"%"', "12.5%"),
        (12.5, "0.0\\%", "12.5%"),
        (0.25, "0%", "25%"),
        (184, "00000", "00184"),
        (7, "000", "007"),
        (3.5, "0.00", "3.5"),
        (5, '0" pezzi (100%)"', "5"),
    ],
)
def test_numeri_di_excel(tmp_path, value, number_format, expected):
    book = openpyxl.Workbook()
    book.active.append(["x"])
    book.active.append([value])
    book.active["A2"].number_format = number_format
    book.save(tmp_path / "n.xlsx")

    assert f"| {expected} |" in body(convert_file(tmp_path / "n.xlsx"))


# 4. moduli PDF compilati


def write_form(path):
    stream = b"BT /F1 11 Tf 60 700 Td (Nome del richiedente:) Tj ET"
    objects = [
        b"<< /Type /Catalog /Pages 2 0 R /AcroForm << /Fields [6 0 R 7 0 R] >> >>",
        b"<< /Type /Pages /Kids [3 0 R] /Count 1 >>",
        b"<< /Type /Page /Parent 2 0 R /MediaBox [0 0 595 842]"
        b" /Resources << /Font << /F1 4 0 R >> >>"
        b" /Contents 5 0 R /Annots [6 0 R 7 0 R] >>",
        b"<< /Type /Font /Subtype /Type1 /BaseFont /Helvetica /Encoding /WinAnsiEncoding >>",
        b"<< /Length %d >>\nstream\n" % len(stream) + stream + b"\nendstream",
        b"<< /Type /Annot /Subtype /Widget /FT /Tx /T (nome) /V (Mario Rossi)"
        b" /Rect [220 695 400 712] >>",
        b"<< /Type /Annot /Subtype /Widget /FT /Tx /T (cifra) /V <FEFF00320035003000300030>"
        b" /Rect [220 650 400 667] >>",
    ]
    data = bytearray(b"%PDF-1.6\n")
    offsets = []
    for number, content in enumerate(objects, start=1):
        offsets.append(len(data))
        data += b"%d 0 obj\n" % number + content + b"\nendobj\n"
    xref = len(data)
    data += b"xref\n0 %d\n0000000000 65535 f \n" % (len(objects) + 1)
    data += b"".join(b"%010d 00000 n \n" % o for o in offsets)
    data += b"trailer\n<< /Size %d /Root 1 0 R >>\nstartxref\n%d\n%%%%EOF\n" % (
        len(objects) + 1,
        xref,
    )
    path.write_bytes(bytes(data))


def test_i_valori_dei_moduli_pdf_restano(tmp_path):
    write_form(tmp_path / "modulo.pdf")

    text = body(convert_file(tmp_path / "modulo.pdf"))

    assert "Mario Rossi" in text and "25000" in text
    assert text.index("Nome del richiedente") < text.index("Mario Rossi")


# 5. a capo e campi di PowerPoint


def test_a_capo_e_campi_di_powerpoint(tmp_path):
    presentation = pptx.Presentation()
    slide = presentation.slides.add_slide(presentation.slide_layouts[6])
    box = slide.shapes.add_textbox(0, 0, 100, 100)
    paragraph = box.text_frame.paragraphs[0]
    paragraph.text = "Totale 100\vEuro non dovuti"
    second = box.text_frame.add_paragraph()
    second.text = "Scadenza: "
    field = parse_pptx_xml(
        f'<a:fld {nsdecls("a")} id="{{1}}" type="datetime1"><a:t>31/12/2026</a:t></a:fld>'
    )
    second._p.append(field)
    presentation.save(tmp_path / "p.pptx")

    text = body(convert_file(tmp_path / "p.pptx"))

    assert "Totale 100\nEuro non dovuti" in text
    assert "Scadenza: 31/12/2026" in text


# 6. equazioni di Word

MATH = 'xmlns:m="http://schemas.openxmlformats.org/officeDocument/2006/math"'


def run(text):
    return f"<m:r><m:t>{text}</m:t></m:r>"


def test_le_equazioni_di_word_restano_e_avvisano(tmp_path):
    equation = (
        f"<m:oMath {MATH}>{run('E=m')}<m:sSup><m:e>{run('c')}</m:e><m:sup>{run('2')}</m:sup>"
        f"</m:sSup>{run('+')}<m:f><m:num>{run('a+1')}</m:num><m:den>{run('b')}</m:den></m:f></m:oMath>"
    )
    document = docx.Document()
    document.add_paragraph("La formula è: ")._p.append(parse_xml(equation))
    document.save(tmp_path / "eq.docx")
    warnings = []

    text = body(convert_file(tmp_path / "eq.docx", on_warning=warnings.append))

    assert "La formula è: E=mc^2+(a+1)/b" in text
    assert len(warnings) == 1 and "equazion" in warnings[0]


# 7. ancora dell'indice dentro il titolo dell'ePub


@pytest.mark.parametrize(
    "heading",
    ['<h2><a id="c"></a>CAPITOLO I</h2>', '<h1><span id="c">CAPITOLO I</span></h1>'],
)
def test_ancora_dentro_il_titolo(tmp_path, heading):
    source = tmp_path / "e.epub"
    write_epub(
        source,
        "e",
        "it",
        [("a.xhtml", page("a", f"{heading}<p>testo</p>"))],
        [("CAPITOLO I", "a.xhtml#c")],
    )

    text = body(convert_file(source))

    assert "\n# CAPITOLO I\n" in f"\n{text}"
    assert "CAPITOLO ICAPITOLO I" not in text


# 8 e 9. trattino morbido e virgolette


@pytest.mark.parametrize(
    ("language", "first", "second", "expected"),
    [
        ("it", "questa è un'infor­", "mazione utile da sapere", "un'informazione utile"),
        ("de", "die wichtige Infor­", "Mation für alle Leute", "InforMation"),
    ],
)
def test_trattino_morbido(language, first, second, expected):
    assert expected in join_lines([first, second], language, set())


@pytest.mark.parametrize(
    "text",
    [
        "È un 'vero' problema",
        "È un 'altro' discorso",
        "un 'esempio molto chiaro' per tutti",
        "il tasto d 'invio'",
        "Il dit un 'oui' timide",
    ],
)
def test_le_virgolette_singole_restano(text):
    assert fix_spacing(text, "it", from_ocr=False) == text
    assert fix_spacing(text, "fr", from_ocr=False) == text


# 10. file esistente scoperto tardi, o creato durante la conversione


@pytest.mark.parametrize("options", [Options(split=True), Options(max_tokens=6000)])
def test_il_file_esistente_si_scopre_subito(tmp_path, options, monkeypatch):
    (tmp_path / "it.md").write_text("mio", encoding="utf-8")
    from mdma.core.converters.pdf import PdfConverter

    monkeypatch.setattr(PdfConverter, "convert", lambda *a: pytest.fail("ha convertito"))

    with pytest.raises(DestinationExistsError):
        convert_file(ROOT / "tests/fixtures/it.pdf", output_dir=tmp_path, options=options)

    assert (tmp_path / "it.md").read_text(encoding="utf-8") == "mio"


def test_un_file_nato_durante_la_conversione_non_si_tocca(tmp_path, isolated_cache):
    destination = tmp_path / "it.md"

    def appear(done, total):
        destination.write_text("mio", encoding="utf-8")

    with pytest.raises(DestinationExistsError):
        convert_file(ROOT / "tests/fixtures/it.pdf", output_dir=tmp_path, on_progress=appear)

    assert destination.read_text(encoding="utf-8") == "mio"
    # Le pagine lette restano: rilanciando non si ricomincia.
    assert list(Path(os.environ["MDMA_CACHE_DIR"]).rglob("*.json"))


# 11. due conversioni dello stesso file


def test_due_conversioni_insieme_non_si_rompono(tmp_path):
    source = tmp_path / "a.pdf"
    source.write_bytes(b"%PDF contenuto")
    first, second = PageCache(source, "x"), PageCache(source, "x")
    first.save(0, {"parts": [1]})
    second.save(0, {"parts": [1]})
    second.save(1, {"parts": [2]})

    first.clear()
    first.close()

    assert second.load(0) == {"parts": [1]} and second.load(1) == {"parts": [2]}
    second.clear()
    second.close()
    assert not list(Path(os.environ["MDMA_CACHE_DIR"]).rglob("*.json"))


def test_una_pagina_salvata_a_meta_si_rilegge(tmp_path):
    source = tmp_path / "a.pdf"
    source.write_bytes(b"%PDF contenuto")
    first = PageCache(source, "x")
    first.save(0, {"parts": []})
    first.close()
    for path in Path(os.environ["MDMA_CACHE_DIR"]).rglob("000000.json"):
        path.write_text("", encoding="utf-8")

    assert not PageCache(source, "x").has(0)


# 12. pulizia dei libri lunghi (senza misurare il tempo)


def test_i_confronti_crescono_con_le_pagine_e_non_di_piu(monkeypatch):
    import random
    import string

    random.seed(1)
    calls = []
    real = cleaning.SequenceMatcher

    def counting(*args, **kwargs):
        calls.append(1)
        return real(*args, **kwargs)

    monkeypatch.setattr(cleaning, "SequenceMatcher", counting)

    def sentence():
        return " ".join("".join(random.choices(string.ascii_lowercase, k=6)) for _ in range(8))

    header = "Manuale di prova per i libri molto lunghi"
    pages = [[line(header), line(sentence()), line(sentence())] for _ in range(600)]

    cleaned = remove_running_lines(pages)

    assert all(len(page) == 2 for page in cleaned)
    assert len(calls) < 600 * 5


# 13 e 14. avvio


def test_ambiente_python_rotto_viene_ricreato(tmp_path, monkeypatch):
    (tmp_path / "pyproject.toml").write_text("[project]\n", encoding="utf-8")
    python = avvio.venv_python(tmp_path / ".venv")
    python.parent.mkdir(parents=True)
    python.write_text("rotto", encoding="utf-8")
    (tmp_path / ".venv" / "vecchio").write_text("x", encoding="utf-8")
    done = []

    def fake(arguments, **kwargs):
        done.append([str(a) for a in arguments])
        if done[-1][1:] == ["-c", ""]:
            return 1
        if "venv" in done[-1]:
            python.parent.mkdir(parents=True)
            python.write_text("", encoding="utf-8")
        return 0

    monkeypatch.setattr(avvio, "run", fake)

    avvio.prepare(tmp_path)

    assert any("venv" in c for c in done)
    assert not (tmp_path / ".venv" / "vecchio").exists()


@pytest.mark.skipif(os.name != "nt", reason="riguarda solo Windows")
def test_cartella_con_accenti(tmp_path):
    project = tmp_path / "città"
    (project / "src").mkdir(parents=True)
    site = project / ".venv" / "Lib" / "site-packages"
    site.mkdir(parents=True)

    avvio.register_sources(project)

    written = (site / "mdma_percorso.pth").read_bytes()
    assert written.decode("mbcs").strip() == str(project / "src")


def test_solo_prepara_fallisce_se_il_programma_non_parte(monkeypatch, tmp_path):
    monkeypatch.setenv("PYTHONPATH", "")
    monkeypatch.setattr(avvio, "prepare", lambda project: Path(sys.executable))
    monkeypatch.setattr(avvio, "run", lambda *a, **k: 1)

    assert avvio.main(["--solo-prepara"]) == 1
    assert str(ROOT / "src") in os.environ["PYTHONPATH"]


# 15. intestazione lunghissima


def test_titolo_lunghissimo_non_fa_perdere_il_testo(tmp_path):
    words = " ".join(f"w{i}" for i in range(900))
    source = tmp_path / "e.epub"
    write_epub(source, "T" * 1400, "it", [("a.xhtml", page("a", f"<p>{words}</p>"))], [])

    folder = convert_file(source, options=Options(max_tokens=500))

    kept = " ".join(body(p) for p in folder.iterdir() if p.name != "00-indice.md")
    assert all(f"w{i}" in kept for i in (0, 450, 899))


# 16. tesseract nella cartella corrente


def test_non_esegue_un_tesseract_trovato_nella_cartella_corrente(tmp_path, monkeypatch):
    name = "tesseract.exe" if os.name == "nt" else "tesseract"
    planted = tmp_path / name
    planted.write_text("", encoding="utf-8")
    planted.chmod(0o755)
    monkeypatch.chdir(tmp_path)
    monkeypatch.setenv("PATH", os.pathsep.join([".", ""]))

    found = tesseract.find_executable()

    assert found is None or Path(found).resolve() != planted.resolve()


def test_i_dati_di_prova_sono_json():
    assert json.dumps({"parts": []})
