"""Rigenera i file Office di prova: python tests/fixtures/genera.py"""

from datetime import datetime
from pathlib import Path

import docx
import openpyxl
import pptx
from docx.opc.constants import RELATIONSHIP_TYPE
from docx.oxml import OxmlElement
from docx.oxml.ns import qn
from pptx.util import Inches

HERE = Path(__file__).parent
LINK = "https://example.org/"

TESTI = {
    "it": {
        "titolo": "Qualità dell'aria",
        "sezione": "Perché misurarla",
        "prima": "La città è ",
        "grassetto": "più pulita",
        "dopo": " all'alba. Vedi ",
        "link": "il rapporto",
        "punti": ["Umidità", "Velocità"],
        "passi": ["Accendi", "Attendi"],
        "tabella": [["Città", "Qualità"], ["Forlì", "così così"]],
        "note": "Ricordare l'età del sensore.",
    },
    "en": {
        "titolo": "Café air quality",
        "sezione": "Why measure it",
        "prima": "The town is ",
        "grassetto": "much cleaner",
        "dopo": " at dawn. See ",
        "link": "the report",
        "punti": ["Humidity", "Wind speed"],
        "passi": ["Switch on", "Wait"],
        "tabella": [["Town", "Rating"], ["York", "naïve “good”"]],
        "note": "Mention the sensor's age.",
    },
    "fr": {
        "titolo": "Qualité de l'air",
        "sezione": "Pourquoi la mesurer ?",
        "prima": "La ville est ",
        "grassetto": "très propre",
        "dopo": " à l'aube. Voir ",
        "link": "le relevé",
        "punti": ["Humidité", "Vitesse"],
        "passi": ["Allumer", "Patienter"],
        "tabella": [["Ville", "Qualité"], ["Orléans", "ça va"]],
        "note": "Rappeler l'âge du capteur.",
    },
    "de": {
        "titolo": "Luftqualität",
        "sezione": "Warum messen?",
        "prima": "Die Straße ist ",
        "grassetto": "völlig sauber",
        "dopo": " im Frühling. Siehe ",
        "link": "den Überblick",
        "punti": ["Feuchte", "Windstärke"],
        "passi": ["Einschalten", "Abwarten"],
        "tabella": [["Straße", "Güte"], ["Köln", "mäßig"]],
        "note": "Alter des Fühlers erwähnen.",
    },
}


def _add_link(paragraph, text, url):
    relation = paragraph.part.relate_to(url, RELATIONSHIP_TYPE.HYPERLINK, is_external=True)
    link = OxmlElement("w:hyperlink")
    link.set(qn("r:id"), relation)
    run = OxmlElement("w:r")
    node = OxmlElement("w:t")
    node.text = text
    run.append(node)
    link.append(run)
    paragraph._p.append(link)


def _add_list(document, items, style):
    # Come Word, scrive la numerazione nel paragrafo e non solo nello stile.
    number = document.styles[style].element.pPr.numPr.numId.val
    for item in items:
        numbering = document.add_paragraph(item, style=style)._p.get_or_add_pPr()
        properties = numbering.get_or_add_numPr()
        properties.get_or_add_ilvl().val = 0
        properties.get_or_add_numId().val = number


def make_docx(path, t):
    document = docx.Document()
    document.add_heading(t["titolo"], level=1)
    document.add_heading(t["sezione"], level=2)
    paragraph = document.add_paragraph(t["prima"])
    paragraph.add_run(t["grassetto"]).bold = True
    paragraph.add_run(t["dopo"])
    _add_link(paragraph, t["link"], LINK)
    _add_list(document, t["punti"], "List Bullet")
    _add_list(document, t["passi"], "List Number")
    table = document.add_table(rows=2, cols=2)
    for row, values in zip(table.rows, t["tabella"], strict=True):
        for cell, value in zip(row.cells, values, strict=True):
            cell.text = value
    document.save(path)


def make_pptx(path, t):
    presentation = pptx.Presentation()

    slide = presentation.slides.add_slide(presentation.slide_layouts[1])
    slide.shapes.title.text = t["titolo"]
    body = slide.placeholders[1].text_frame
    body.text = t["punti"][0]
    nested = body.add_paragraph()
    nested.text = t["punti"][1]
    nested.level = 1
    slide.notes_slide.notes_text_frame.text = t["note"]

    slide = presentation.slides.add_slide(presentation.slide_layouts[6])
    box = slide.shapes.add_textbox(Inches(1), Inches(1), Inches(6), Inches(1))
    run = box.text_frame.paragraphs[0].add_run()
    run.text = t["link"]
    run.hyperlink.address = LINK
    table = slide.shapes.add_table(2, 2, Inches(1), Inches(3), Inches(6), Inches(1)).table
    for y, values in enumerate(t["tabella"]):
        for x, value in enumerate(values):
            table.cell(y, x).text = value

    presentation.save(path)


def make_xlsx(path, t):
    workbook = openpyxl.Workbook()
    sheet = workbook.active
    sheet.title = t["tabella"][0][0]
    for values in t["tabella"]:
        sheet.append(values)

    numbers = workbook.create_sheet(t["tabella"][0][1])
    numbers.append([t["punti"][0], t["punti"][1], t["passi"][0]])
    numbers.append([datetime(2026, 3, 5), 0.25, 3.0])
    numbers["B2"].number_format = "0%"
    numbers.append([None, None, None])
    numbers.append(["a|b", "riga 1\nriga 2", True])

    workbook.create_sheet("Vuoto")
    workbook.save(path)


if __name__ == "__main__":
    for language, texts in TESTI.items():
        make_docx(HERE / f"{language}.docx", texts)
        make_pptx(HERE / f"{language}.pptx", texts)
        make_xlsx(HERE / f"{language}.xlsx", texts)
