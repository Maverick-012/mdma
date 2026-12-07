import pytest
from fixtures.genera_pdf import LIBRI

from mdma.core.convert import convert_file
from mdma.core.headings import count_numbered, mark_headings
from mdma.core.ocr.tesseract import TesseractEngine

BODY = 20


def line(text, height=BODY, paragraph=0):
    return {"k": "line", "t": text, "s": 0, "p": paragraph, "h": height}


def headings(*items):
    return [(i["level"], i["t"]) for i in mark_headings(list(items), BODY) if i.get("level")]


@pytest.mark.parametrize(
    ("text", "level"),
    [
        ("7.1 PREPROCESSING", 2),
        ("7.1.1 Scelta e definizione del tipo di elemento", 3),
        ("2.3.4.1 Dettagli ulteriori", 4),
        ("Esercitazione N. 7", 1),
        ("Capitolo 3", 1),
        ("Chapter IV", 1),
        ("Chapitre 2 : Les résultats", 1),
        ("Kapitel 5", 1),
    ],
)
def test_titoli_riconosciuti_dalla_numerazione(text, level):
    assert headings(line(text)) == [(level, text)]


@pytest.mark.parametrize(
    "text",
    [
        "0.1 m di diametro",
        "2.5 W/m°C = conducibilità",
        "1 comandi shell corrispondenti sono:",
        "3.2 Il risultato è mostrato in figura.",
        "7.1 PREPROCESSING .......... 148",
        "1.2 Definizione del materiale 23",
        "Esercitazione N.1: conduzione in uno strato piano composto 7",
        "Parte del calore viene dispersa",
        "UTILITY MENU",
        "PLPATH,TEMP",
        "96.177",
    ],
)
def test_righe_che_non_sono_titoli(text):
    assert headings(line(text)) == []


def test_il_titolo_in_maiuscolo_si_unisce_al_numero_di_capitolo():
    found = headings(
        line("Esercitazione N. 7", paragraph=0),
        line("ANALISI TERMO-STRUTTURALE DI UN DISCO", paragraph=1),
        line("SOTTILE", paragraph=2),
        line("Un disco sottile di diametro 0.1 m è soggetto a calore.", paragraph=3),
    )

    assert found == [(1, "Esercitazione N. 7: ANALISI TERMO-STRUTTURALE DI UN DISCO SOTTILE")]


@pytest.mark.parametrize(
    "word", ["PREFAZIONE", "INTRODUZIONE", "BIBLIOGRAFIA", "CONTENTS", "EINLEITUNG"]
)
def test_parti_del_libro_senza_numero(word):
    assert headings(line(word)) == [(1, word)]


def test_caratteri_grandi():
    assert headings(line("Come misurare l'umidità", height=38)) == [(1, "Come misurare l'umidità")]
    assert headings(line("Un sottotitolo evidente", height=29)) == [(2, "Un sottotitolo evidente")]
    assert headings(line("x y 1 2", height=40)) == []


def test_il_titolo_diventa_un_paragrafo_a_se():
    items = mark_headings([line("testo prima"), line("7.2 SOLUZIONE"), line("testo dopo")], BODY)

    assert len({item["p"] for item in items}) == 3


@pytest.mark.skipif(not TesseractEngine().is_available(), reason="Tesseract non installato")
@pytest.mark.parametrize("language", sorted(LIBRI))
def test_titolo_in_una_scansione(tmp_path, language):
    from pathlib import Path

    source = Path(__file__).parent / "fixtures" / f"{language}_scansione.pdf"

    text = convert_file(source, output_dir=tmp_path).read_text(encoding="utf-8")

    titles = [row for row in text.splitlines() if row.startswith("#")]
    assert len(titles) == 1, titles
    assert titles[0].replace("’", "'") == f"# {LIBRI[language]['titolo']}"


def test_in_un_libro_numerato_l_altezza_non_conta():
    items = [line("Maximum number of iterations", height=40), line("7.1 PREPROCESSING")]

    marked = mark_headings(items, BODY, use_size=False)

    assert [item.get("level") for item in marked] == [None, 2]


def test_conta_i_titoli_numerati():
    items = [line("Esercitazione N. 1"), line("1.1 PREPROCESSING"), line("Testo grande", height=60)]

    assert count_numbered(items) == 2


@pytest.mark.parametrize(
    "text",
    ["[SFA] Apply Bulk Temp on areas", "Graph Data | Apply", "SE,rad_matrix WRITE", "of use nodes"],
)
def test_scritte_di_finestre_non_diventano_titoli(text):
    assert headings(line(text, height=45)) == []


def test_la_barra_rovesciata_non_sta_nei_titoli():
    assert headings(line("19.8 VII \\")) == []
    assert headings(line(r"Run \ Apply Cancel", height=45)) == []
