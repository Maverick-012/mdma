from pathlib import Path

import pypdfium2 as pdfium
import pytest
from fixtures.genera_pdf import LIBRI

from mdma import cli
from mdma.core.convert import convert_file
from mdma.core.errors import CorruptFileError, InvalidOptionError, OcrUnavailableError
from mdma.core.ocr.tesseract import TesseractEngine
from mdma.core.options import Options

FIXTURES = Path(__file__).parent / "fixtures"
LANGUAGES = sorted(LIBRI)
needs_tesseract = pytest.mark.skipif(
    not TesseractEngine().is_available(), reason="Tesseract non installato"
)


@pytest.fixture(autouse=True)
def private_cache(tmp_path_factory, monkeypatch):
    folder = tmp_path_factory.mktemp("cache")
    monkeypatch.setenv("MDMA_CACHE_DIR", str(folder))
    return folder


def convert(name, tmp_path, warnings=None, steps=None, **options):
    result = convert_file(
        FIXTURES / name,
        output_dir=tmp_path,
        overwrite=True,
        options=Options(**options),
        on_warning=None if warnings is None else warnings.append,
        on_progress=None if steps is None else lambda *s: steps.append(s),
    )
    return result.read_text(encoding="utf-8")


def flat(text):
    return " ".join(text.replace("'", "’").split())


def assert_has(text, expected):
    assert flat(expected) in flat(text)


@pytest.mark.parametrize("language", LANGUAGES)
def test_pdf_con_testo(tmp_path, language):
    book = LIBRI[language]

    text = convert(f"{language}.pdf", tmp_path)

    assert f"lingua: {language}\n" in text
    assert "pagine: 3\n" in text
    assert f"# {book['titolo']}\n" in text
    for page in book["pagine"]:
        for expected in page:
            assert expected in text
    header, row = book["tabella"]
    assert f"| {header[0]} | {header[1]} |\n| --- | --- |\n| {row[0]} | {row[1]} |" in text
    assert text.count(row[0]) == 1
    assert book["testata"] not in text
    assert not any(line.strip() in {"1", "2", "3"} for line in text.splitlines())


def test_due_colonne_in_ordine_di_lettura(tmp_path):
    text = convert("colonne.pdf", tmp_path)

    positions = [
        text.index(marker)
        for marker in (
            "Giornale",
            "Sinistra riga 1",
            "Sinistra riga 8",
            "Destra riga 1",
            "Destra riga 8",
        )
    ]
    assert positions == sorted(positions)


@needs_tesseract
@pytest.mark.parametrize("language", LANGUAGES)
def test_scansione_con_lingua_rilevata_da_sola(tmp_path, language):
    book = LIBRI[language]
    steps = []

    text = convert(f"{language}_scansione.pdf", tmp_path, steps=steps)

    assert f"lingua: {language}\n" in text
    for page in book["pagine"]:
        for expected in page:
            assert_has(text, expected)
    assert_has(text, book["titolo"])
    assert flat(book["testata"]) not in flat(text)
    assert steps[-1] == (3, 3)
    assert [done for done, _ in steps] == sorted(done for done, _ in steps)


@needs_tesseract
def test_pagine_affiancate_non_si_mescolano(tmp_path):
    book = LIBRI["it"]

    text = convert("it_affiancate.pdf", tmp_path)

    first, second = book["pagine"][0], book["pagine"][1]
    assert_has(text, " ".join(first))
    assert_has(text, " ".join(second))
    assert flat(text).index(flat(first[-1])) < flat(text).index(flat(second[0]))


@needs_tesseract
def test_pdf_misto_usa_l_ocr_solo_dove_serve(tmp_path, monkeypatch):
    calls = []
    original = TesseractEngine.recognize

    def spy(self, image, languages):
        calls.append(languages)
        return original(self, image, languages)

    monkeypatch.setattr(TesseractEngine, "recognize", spy)

    text = convert("it_misto.pdf", tmp_path, languages=("it",))

    assert calls == [("it",)]
    assert LIBRI["it"]["pagine"][0][0] in text
    assert_has(text, LIBRI["it"]["pagine"][1][0])


@needs_tesseract
def test_solo_alcune_pagine(tmp_path):
    book = LIBRI["en"]

    text = convert("en_scansione.pdf", tmp_path, pages="2")

    assert_has(text, book["pagine"][1][0])
    assert flat(book["pagine"][0][0]) not in flat(text)
    assert "pagine: 1\n" in text


def test_pagine_inesistenti(tmp_path):
    with pytest.raises(InvalidOptionError, match="3 pagine"):
        convert("it.pdf", tmp_path, pages="9")


@needs_tesseract
def test_riprende_dopo_un_interruzione(tmp_path, monkeypatch, private_cache):
    original = TesseractEngine.recognize
    calls = []

    def interrupted(self, image, languages):
        if len(calls) == 2:
            raise KeyboardInterrupt
        calls.append(1)
        return original(self, image, languages)

    monkeypatch.setattr(TesseractEngine, "recognize", interrupted)
    with pytest.raises(KeyboardInterrupt):
        convert("de_scansione.pdf", tmp_path, languages=("de",), workers=1)
    assert list(private_cache.rglob("*.json"))
    assert not (tmp_path / "de_scansione.md").exists()

    calls.clear()
    monkeypatch.setattr(
        TesseractEngine,
        "recognize",
        lambda self, image, languages: calls.append(1) or original(self, image, languages),
    )
    warnings = []
    text = convert("de_scansione.pdf", tmp_path, languages=("de",), workers=1, warnings=warnings)

    assert len(calls) == 1
    assert any("già lette" in warning for warning in warnings)
    for page in LIBRI["de"]["pagine"]:
        assert_has(text, page[0])
    assert not list(private_cache.rglob("*.json"))


def test_ocr_disattivato_su_una_scansione(tmp_path):
    with pytest.raises(OcrUnavailableError, match="disattivato"):
        convert("it_scansione.pdf", tmp_path, ocr="off")


def test_ocr_disattivato_su_un_pdf_misto(tmp_path):
    warnings = []

    text = convert("it_misto.pdf", tmp_path, ocr="off", warnings=warnings)

    assert LIBRI["it"]["pagine"][0][0] in text
    assert any("1 pagina scansionata" in warning for warning in warnings)


def test_motore_ocr_assente(tmp_path, monkeypatch):
    monkeypatch.setattr("mdma.core.ocr.tesseract.find_executable", lambda: None)

    with pytest.raises(OcrUnavailableError, match="Tesseract"):
        convert("it_scansione.pdf", tmp_path)

    warnings = []
    text = convert("it_misto.pdf", tmp_path, warnings=warnings)
    assert LIBRI["it"]["pagine"][0][0] in text
    assert any("Tesseract" in warning for warning in warnings)


@needs_tesseract
def test_pacchetto_lingua_mancante(tmp_path, monkeypatch):
    monkeypatch.setattr(TesseractEngine, "languages", lambda self: {"it", "en"})
    warnings = []

    convert("it_scansione.pdf", tmp_path, languages=("it", "de"), warnings=warnings)

    assert any("tedesco" in warning for warning in warnings)


@needs_tesseract
def test_ocr_forzato_anche_sul_testo(tmp_path, monkeypatch):
    calls = []
    original = TesseractEngine.recognize
    monkeypatch.setattr(
        TesseractEngine,
        "recognize",
        lambda self, image, languages: calls.append(1) or original(self, image, languages),
    )

    convert("it.pdf", tmp_path, ocr="force", languages=("it",))

    assert len(calls) == 3


def test_pdf_danneggiato(tmp_path):
    source = tmp_path / "rotto.pdf"
    source.write_bytes(b"%PDF-1.4 niente")

    with pytest.raises(CorruptFileError, match="danneggiato"):
        convert_file(source)


def test_pdf_senza_contenuto(tmp_path):
    source = tmp_path / "bianco.pdf"
    document = pdfium.PdfDocument.new()
    document.new_page(595, 842)
    document.save(source)

    with pytest.raises(Exception, match="vuoto"):
        convert_file(source)


def test_opzioni_dalla_riga_di_comando(tmp_path, capsys):
    code = cli.main([str(FIXTURES / "fr.pdf"), "-o", str(tmp_path), "--pagine", "1", "--ocr", "no"])

    assert code == 0
    assert "pagine: 1\n" in (tmp_path / "fr.md").read_text(encoding="utf-8")
    assert "Avanzamento: 1 di 1" in capsys.readouterr().err


@pytest.mark.parametrize("args", [["--lingua", "es"], ["--ocr", "forse"], ["--pagine", "x"]])
def test_opzioni_sbagliate(tmp_path, capsys, args):
    assert cli.main([str(FIXTURES / "it.pdf"), "-o", str(tmp_path), *args]) == 1
    assert capsys.readouterr().err.startswith("Errore: ")
