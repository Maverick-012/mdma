from pathlib import Path

import pytest
from fixtures.genera_pdf import LIBRI, book_page, spread
from PIL import Image, ImageDraw

from mdma.core.cleaning import remove_running_lines
from mdma.core.document import Document
from mdma.core.errors import InvalidOptionError
from mdma.core.language import detect_language
from mdma.core.ocr.tesseract import TesseractEngine
from mdma.core.options import parse_languages, parse_pages
from mdma.core.scan import split_spread
from mdma.core.writer import write_markdown


@pytest.mark.parametrize("language", sorted(LIBRI))
def test_rileva_le_quattro_lingue(language):
    text = " ".join(line for page in LIBRI[language]["pagine"] for line in page)

    assert detect_language([text]) == language


def test_la_maggioranza_delle_pagine_vince():
    italian = " ".join(LIBRI["it"]["pagine"][0])
    menu = "Main Menu > General Postproc > Path Operations > Plot Path Item"

    assert detect_language([italian, menu, " ".join(LIBRI["it"]["pagine"][1])]) == "it"


@pytest.mark.parametrize("texts", [[], [""], ["12 34 56"]])
def test_lingua_incerta(texts):
    assert detect_language(texts) is None


@pytest.mark.parametrize(
    ("text", "expected"),
    [("1-3", [0, 1, 2]), ("2", [1]), ("3, 1-2,2", [0, 1, 2]), ("4-", [3, 4]), (None, range(5))],
)
def test_intervallo_di_pagine(text, expected):
    assert parse_pages(text, 5) == list(expected)


@pytest.mark.parametrize("text", ["0", "6", "3-1", "a", "1--2", ""])
def test_intervallo_non_valido(text):
    with pytest.raises(InvalidOptionError, match="pagine"):
        parse_pages(text, 5)


def test_lingue_scelte_a_mano():
    assert parse_languages("it, de") == ("it", "de")
    assert parse_languages("auto") == ()
    assert parse_languages(None) == ()
    with pytest.raises(InvalidOptionError, match="it, en, fr, de"):
        parse_languages("es")


def test_divide_due_pagine_affiancate():
    halves = split_spread(spread(LIBRI["it"], 1, 2))

    assert len(halves) == 2
    assert halves[0].width + halves[1].width == 2480
    assert abs(halves[0].width - 1240) < 150


def test_non_divide_una_pagina_verticale():
    assert len(split_spread(book_page(LIBRI["it"], 1))) == 1


def test_non_divide_una_pagina_orizzontale_a_tutta_larghezza():
    image = Image.new("L", (2000, 1200), 255)
    draw = ImageDraw.Draw(image)
    for y in range(100, 1100, 60):
        draw.rectangle((100, y, 1900, y + 20), fill=0)

    assert len(split_spread(image)) == 1


def line(text, paragraph=0):
    return {"k": "line", "t": text, "s": 0, "p": paragraph}


def test_toglie_testate_ripetute_e_numeri_di_pagina():
    headers = ["Manuale di prova", "Manuale di prova", "Manua1e di prova", "Manuale di prova"]
    first = ["La nebbia copre il porto", "Arrivano i pescatori", "Il mercato apre", "Cala la sera"]
    last = [
        "con le reti ancora bagnate.",
        "e scaricano le casse.",
        "tra voci e odori.",
        "sul molo.",
    ]
    pages = [
        [line(header), line(first[n]), line(last[n]), line(f"{n + 1}")]
        for n, header in enumerate(headers)
    ]

    cleaned = remove_running_lines(pages)

    assert [[item["t"] for item in page] for page in cleaned] == [
        [first[n], last[n]] for n in range(4)
    ]


def test_non_toglie_parole_brevi_che_si_ripetono():
    pages = [[line("shell:"), line(word)] for word in ("EPLOT", "PLPATH", "PRPATH", "PDEF")]

    assert remove_running_lines(pages) == pages


def test_con_poche_pagine_non_toglie_testo_ripetuto():
    pages = [[line("Titolo uguale"), line("corpo")], [line("Titolo uguale"), line("altro")]]

    assert remove_running_lines(pages) == pages


def test_l_intestazione_vede_i_dati_scoperti_durante_la_lettura(tmp_path):
    document = Document(title="t", source="s", blocks=[])

    def blocks():
        document.language = "fr"
        yield "corps"

    document.blocks = blocks()
    destination = tmp_path / "a.md"
    write_markdown(document, destination)

    assert "lingua: fr\n" in destination.read_text(encoding="utf-8")
    assert list(tmp_path.iterdir()) == [destination]


needs_tesseract = pytest.mark.skipif(
    not TesseractEngine().is_available(), reason="Tesseract non installato"
)


@needs_tesseract
@pytest.mark.parametrize("language", sorted(LIBRI))
def test_tesseract_legge_le_quattro_lingue(language):
    lines = TesseractEngine().recognize(book_page(LIBRI[language], 2), (language,))

    # Lettere e accenti devono essere esatti. Gli spazi no: a seconda del sistema Tesseract
    # a volte ne perde uno (su Mac legge «Aclosed»).
    def compact(value):
        return "".join(value.split()).replace("'", "’")

    text = compact(" ".join(item["t"] for item in lines))
    for expected in LIBRI[language]["pagine"][1]:
        assert compact(expected) in text


def test_tesseract_assente(monkeypatch):
    monkeypatch.setattr("mdma.core.ocr.tesseract.find_executable", lambda: None)

    engine = TesseractEngine()

    assert not engine.is_available()
    assert engine.languages() == set()
    assert "UB-Mannheim" in engine.install_help() or "tesseract" in engine.install_help()


def test_i_percorsi_di_prova_esistono():
    assert (Path(__file__).parent / "fixtures" / "it_affiancate.pdf").is_file()


HEADER = "Introduzione all'analisi termica con il codice di calcolo Ansys"
BODY = ["La nebbia copre il porto", "Arrivano i pescatori", "Il mercato apre presto"]


def test_toglie_una_testata_lunga_anche_in_mezzo_alla_pagina():
    pages = [[line(HEADER), line(text)] for text in BODY]
    filler = [line(f"frase {word} del testo") for word in "alfa beta gamma delta".split()]
    long_page = [*filler, *filler, line(HEADER), *filler, *filler]

    cleaned = remove_running_lines([*pages, long_page])

    assert line(HEADER) not in cleaned[-1]
    assert len(cleaned[-1]) == len(long_page) - 1


@pytest.mark.parametrize(
    "damaged",
    ["‘analisi termica con il codice di cal x", "n ione all'analisi termica con il codice di 0"],
)
def test_toglie_una_testata_letta_a_meta(damaged):
    pages = [[line(HEADER), line(text)] for text in BODY]

    cleaned = remove_running_lines([*pages, [line(damaged), line("Cala la sera sul molo")]])

    assert [item["t"] for item in cleaned[-1]] == ["Cala la sera sul molo"]


def test_il_titolo_in_copertina_resta():
    cover = [
        line("Mario Rossi"),
        line("Facoltà"),
        line("Dispense"),
        line(HEADER),
        line("2010"),
        line("Padova"),
        line("Italia"),
    ]
    pages = [[line(HEADER), line(text)] for text in BODY]

    assert line(HEADER) in remove_running_lines([cover, *pages])[0]
