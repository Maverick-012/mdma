from pathlib import Path

import pytest
from fixtures.genera_pdf import LIBRI

from mdma.core.cleaning import tidy_lines
from mdma.core.convert import convert_file
from mdma.core.options import Options
from mdma.core.reflow import fix_spacing, is_noise, join_lines, merge_broken

FIXTURES = Path(__file__).parent / "fixtures"


def convert(source, tmp_path, **options):
    result = convert_file(source, output_dir=tmp_path, options=Options(**options))
    return result.read_text(encoding="utf-8")


@pytest.mark.parametrize("extension", ["docx", "pptx", "pdf", "epub"])
@pytest.mark.parametrize("language", sorted(LIBRI))
def test_la_lingua_e_in_ogni_intestazione(tmp_path, language, extension):
    assert f"lingua: {language}\n" in convert(FIXTURES / f"{language}.{extension}", tmp_path)


@pytest.mark.parametrize("language", sorted(LIBRI))
def test_la_lingua_di_un_file_di_testo(tmp_path, language):
    source = tmp_path / "nota.txt"
    source.write_text(" ".join(LIBRI[language]["pagine"][0]), encoding="utf-8")

    assert f"lingua: {language}\n" in convert(source, tmp_path)


def test_la_lingua_scelta_a_mano_vince(tmp_path):
    text = convert(FIXTURES / "it.docx", tmp_path, languages=("fr",))

    assert "lingua: fr\n" in text


def test_senza_testo_sufficiente_la_lingua_si_omette(tmp_path):
    source = tmp_path / "numeri.txt"
    source.write_text("12 34 56\n78 90", encoding="utf-8")

    assert "lingua:" not in convert(source, tmp_path)


def tidy(text):
    return "".join(tidy_lines(text.splitlines(keepends=True)))


def test_pulizia_comune():
    dirty = "ﬁne é co­sì​   x   \n\n\n\n  rientro\t\n\n\n"

    assert tidy(dirty) == "fine é così   x  \n\n  rientro\n"


def test_la_pulizia_non_tocca_il_codice():
    code = "```\nuno   \n\n\n\ndue\n```\n"

    assert tidy(code) == code


@pytest.mark.parametrize(
    ("language", "lines", "expected"),
    [
        ("it", ["la distribuzione della tempera-", "tura nel cilindro"],
         "la distribuzione della temperatura nel cilindro"),
        ("it", ["si misura con il sensore dell'", "acqua calda"],
         "si misura con il sensore dell'acqua calda"),
        ("en", ["the temperature of the cylin-", "der is measured"],
         "the temperature of the cylinder is measured"),
        ("fr", ["la température est peut-", "être trop haute"],
         "la température est peut-être trop haute"),
        ("fr", ["à quelle heure arrive-t-", "il à la maison"],
         "à quelle heure arrive-t-il à la maison"),
        ("fr", ["la mesure de la tempéra-", "ture du cylindre"],
         "la mesure de la température du cylindre"),
        ("de", ["wir prüfen die Tempera-", "tur im Zylinder"],
         "wir prüfen die Temperatur im Zylinder"),
        ("de", ["Angebote für die Haus-", "und Gartenarbeit"],
         "Angebote für die Haus- und Gartenarbeit"),
        ("de", ["bitte senden Sie eine E-", "Mail an das Büro"],
         "bitte senden Sie eine E-Mail an das Büro"),
    ],
)  # fmt: skip
def test_sillabazione_secondo_la_lingua(language, lines, expected):
    assert join_lines(lines, language, set()) == expected


def test_il_trattino_vero_resta_se_compare_altrove():
    lines = ["il metodo termo-", "strutturale usato"]

    assert join_lines(lines, "it", {"termo-strutturale"}) == "il metodo termo-strutturale usato"
    assert join_lines(lines, "it", set()) == "il metodo termostrutturale usato"


@pytest.mark.parametrize(
    "lines",
    [
        ["PATH, rad, 14,30,1", "PPATH,1,37", "PPATH,2,41"],
        ["si definiscono le grandezze seguenti:", "- la temperatura", "- il flusso"],
        ["L1 = 0.2 m", "L2 = 0.1 m e la superficie esterna del muro"],
        ["I comandi sono i seguenti, in ordine:", "/PNUM,NODE,1"],
    ],
)
def test_comandi_elenchi_e_dati_restano_su_righe_separate(lines):
    assert join_lines(lines, "it", set()) == "\n".join(lines)


@pytest.mark.parametrize(
    ("language", "text", "expected"),
    [
        ("it", "l ’ acqua e dell ‘analisi", "l’acqua e dell’analisi"),
        ("fr", "l ‘eau d ' hiver", "l’eau d’hiver"),
        ("en", "the ‘ best ’ way", "the ‘ best ’ way"),
        ("it", "si dice : ecco , vedi ?", "si dice: ecco, vedi?"),
        ("de", "Warum messen ? Darum !", "Warum messen? Darum!"),
        ("fr", "Où est-il? Voici: là!", "Où est-il ? Voici : là !"),
        ("fr", "à 12:30 sur http://x.fr", "à 12:30 sur http://x.fr"),
        ("it", "valori .03 e .06", "valori .03 e .06"),
    ],
)
def test_apostrofi_e_punteggiatura(language, text, expected):
    assert fix_spacing(text, language, from_ocr=True) == expected


def test_la_punteggiatura_di_un_pdf_vero_non_si_tocca():
    assert fix_spacing("Voici: là!", "fr", from_ocr=False) == "Voici: là!"


@pytest.mark.parametrize("text", ["||", "— TT", "T T T", "ra", "AN", "~ = _"])
def test_rumore_delle_figure(text):
    assert is_noise(text)


@pytest.mark.parametrize("text", ["Sì.", "No", "42", "Fig. 1", "shell:", "Ja"])
def test_non_e_rumore(text):
    assert not is_noise(text)


def test_pdf_con_paragrafi_ricomposti(tmp_path):
    book = LIBRI["it"]

    text = convert(FIXTURES / "it.pdf", tmp_path)

    assert f"\n{' '.join(book['pagine'][0])}\n" in text


def test_riunisce_una_frase_spezzata_in_due_paragrafi():
    first = ["E' possibile visualizzare la distribuzione di temperatura radiale lungo un"]
    second = ["percorso definito dall'utente selezionando i nodi."]

    assert merge_broken([first, second]) == [first + second]


@pytest.mark.parametrize(
    ("first", "second"),
    [
        ("Questa frase è lunga abbastanza e finisce con il punto, come si deve.", "poi altro"),
        ("Questa riga è lunga abbastanza ma dopo comincia un paragrafo nuovo di zecca", "Ora"),
        ("riga corta", "segue in minuscolo"),
        ("si usano i comandi seguenti, da scrivere nella finestra dei comandi di Ansys", "- uno"),
    ],
)
def test_non_riunisce_paragrafi_distinti(first, second):
    assert merge_broken([[first], [second]]) == [[first], [second]]
