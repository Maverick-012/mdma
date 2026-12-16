import zipfile

import docx
import openpyxl
import pptx
import pytest
from fixtures.genera import TESTI
from openpyxl.chart import BarChart, Reference
from pptx.chart.data import CategoryChartData
from pptx.enum.chart import XL_CHART_TYPE
from pptx.util import Inches
from test_office import LANGUAGES, convert_body

from mdma.core.converters.charts import parse_chart, to_markdown


def make_chart_workbook(path, t):
    """Un foglio con due righe di dati e un grafico a barre (senza valori in cache)."""
    header = t["tabella"][0]
    workbook = openpyxl.Workbook()
    sheet = workbook.active
    sheet.title = "Dati"
    sheet.append(header)
    sheet.append([t["punti"][0], 10])
    sheet.append([t["punti"][1], 20])
    chart = BarChart()
    chart.title = t["titolo"]
    chart.add_data(Reference(sheet, min_col=2, min_row=1, max_row=3), titles_from_data=True)
    chart.set_categories(Reference(sheet, min_col=1, min_row=2, max_row=3))
    sheet.add_chart(chart, "E2")
    workbook.save(path)


@pytest.mark.parametrize("language", LANGUAGES)
def test_grafico_a_barre_dopo_il_foglio(tmp_path, language):
    t = TESTI[language]
    header = t["tabella"][0]
    source = tmp_path / "grafico.xlsx"
    make_chart_workbook(source, t)

    body = convert_body(source, tmp_path)

    rows = f"| {t['punti'][0]} | 10 |\n| {t['punti'][1]} | 20 |\n"
    assert body == (
        f"## Dati\n\n| {header[0]} | {header[1]} |\n| --- | --- |\n{rows}\n"
        f"### Grafico: {t['titolo']}\n\nTipo: barre.\n\n"
        f"| Categoria | {header[1]} |\n| --- | --- |\n{rows}"
    )


def cache_xml(items):
    """I valori salvati accanto a un riferimento: numeri o testo."""
    numbers = all(isinstance(item, int | float) for item in items)
    points = "".join(f'<c:pt idx="{i}"><c:v>{v}</c:v></c:pt>' for i, v in enumerate(items))
    ref, tag = ("numRef", "numCache") if numbers else ("strRef", "strCache")
    return ref, f'<c:{tag}><c:ptCount val="{len(items)}"/>{points}</c:{tag}>'


def series_xml(name, categories, values, tags=("cat", "val")):
    def part(tag, formula, items):
        ref, cache = cache_xml(items)
        return f"<c:{tag}><c:{ref}><c:f>{formula}</c:f>{cache}</c:{ref}></c:{tag}>"

    return (
        f"<c:ser>{part('tx', 'Dati!$B$1', [name])}"
        f"{part(tags[0], 'Dati!$A$2:$A$3', categories)}"
        f"{part(tags[1], 'Dati!$B$2:$B$3', values)}</c:ser>"
    )


def chart_space(title, plot, axes=()):
    """Un grafico come lo salva Excel. axes: [(tipo di asse, posizione, titolo)]."""
    axes_xml = "".join(
        f'<c:{tag}><c:axPos val="{position}"/>'
        f"<c:title><c:tx><c:rich><a:p><a:r><a:t>{text}</a:t></a:r></a:p></c:rich></c:tx></c:title>"
        f"</c:{tag}>"
        for tag, position, text in axes
    )
    return (
        '<c:chartSpace xmlns:c="http://schemas.openxmlformats.org/drawingml/2006/chart" '
        'xmlns:a="http://schemas.openxmlformats.org/drawingml/2006/main"><c:chart>'
        f"<c:title><c:tx><c:rich><a:p><a:r><a:t>{title}</a:t></a:r></a:p></c:rich></c:tx></c:title>"
        f"<c:plotArea>{plot}{axes_xml}</c:plotArea></c:chart></c:chartSpace>"
    ).encode()


def chart_xml(kind, title, name, categories, values, axes=(), tags=("cat", "val")):
    plot = f"<c:{kind}>{series_xml(name, categories, values, tags)}</c:{kind}>"
    return chart_space(title, plot, axes)


@pytest.mark.parametrize(
    ("kind", "label"),
    [
        ("barChart", "barre"),
        ("lineChart", "linee"),
        ("pieChart", "torta"),
        ("areaChart", "area"),
        ("doughnutChart", "ciambella"),
        ("radarChart", "radar"),
        ("bar3DChart", "barre"),
        ("line3DChart", "linee"),
        ("pie3DChart", "torta"),
        ("area3DChart", "area"),
    ],
)
@pytest.mark.parametrize("language", LANGUAGES)
def test_grafico_con_valori_salvati_senza_leggere_le_celle(language, kind, label):
    t = TESTI[language]
    xml = chart_xml(kind, t["titolo"], t["tabella"][0][1], t["punti"], [1.5, 2])

    result = to_markdown(parse_chart(xml))

    assert result == (
        f"### Grafico: {t['titolo']}\n\nTipo: {label}.\n\n"
        f"| Categoria | {t['tabella'][0][1]} |\n| --- | --- |\n"
        f"| {t['punti'][0]} | 1.5 |\n| {t['punti'][1]} | 2 |\n\n"
    )


def test_grafico_senza_valori_da_avviso_e_non_scrive_tabelle_vuote(tmp_path):
    source = tmp_path / "orfano.xlsx"
    workbook = openpyxl.Workbook()
    sheet = workbook.active
    sheet.title = "Dati"
    sheet.append(["Voce", "Valore"])
    sheet.append(["a", 1])
    temp = workbook.create_sheet("Temp")
    temp.append(["x", 5])
    chart = BarChart()
    chart.title = "Perso"
    chart.add_data(Reference(temp, min_col=2, min_row=1, max_row=1))
    sheet.add_chart(chart, "E2")
    del workbook["Temp"]  # il grafico punta a celle che non esistono più
    workbook.save(source)
    warnings = []

    body = convert_body(source, tmp_path, on_warning=warnings.append)

    assert "Grafico" not in body
    assert len(warnings) == 1
    assert "«Dati»" in warnings[0] and "«Perso»" in warnings[0] and "valori" in warnings[0]


@pytest.mark.parametrize("language", LANGUAGES)
def test_grafico_in_powerpoint(tmp_path, language):
    t = TESTI[language]
    source = tmp_path / "grafico.pptx"
    presentation = pptx.Presentation()
    slide = presentation.slides.add_slide(presentation.slide_layouts[5])
    slide.shapes.title.text = t["sezione"]
    data = CategoryChartData()
    data.categories = t["punti"]
    data.add_series(t["tabella"][0][1], (10, 20))
    frame = slide.shapes.add_chart(
        XL_CHART_TYPE.COLUMN_CLUSTERED, Inches(1), Inches(2), Inches(6), Inches(4), data
    )
    frame.chart.has_title = True
    frame.chart.chart_title.text_frame.text = t["titolo"]
    presentation.save(source)

    body = convert_body(source, tmp_path)

    assert body == (
        f"## Slide 1: {t['sezione']}\n\n"
        f"### Grafico: {t['titolo']}\n\nTipo: barre.\n\n"
        f"| Categoria | {t['tabella'][0][1]} |\n| --- | --- |\n"
        f"| {t['punti'][0]} | 10 |\n| {t['punti'][1]} | 20 |\n"
    )


def make_docx_with_chart(path, t):
    """Due paragrafi con un grafico in mezzo: python-docx non sa crearlo, lo aggiungo io."""
    document = docx.Document()
    document.add_paragraph(t["sezione"])
    document.add_paragraph(t["note"])
    document.save(path)
    inline = (
        "<w:p><w:r><w:drawing><wp:inline "
        'xmlns:wp="http://schemas.openxmlformats.org/drawingml/2006/wordprocessingDrawing">'
        '<a:graphic xmlns:a="http://schemas.openxmlformats.org/drawingml/2006/main">'
        '<a:graphicData uri="http://schemas.openxmlformats.org/drawingml/2006/chart">'
        '<c:chart xmlns:c="http://schemas.openxmlformats.org/drawingml/2006/chart" '
        'xmlns:r="http://schemas.openxmlformats.org/officeDocument/2006/relationships" '
        'r:id="rIdGrafico"/></a:graphicData></a:graphic></wp:inline></w:drawing></w:r></w:p>'
    )
    relation = (
        '<Relationship Id="rIdGrafico" Target="charts/chart1.xml" '
        'Type="http://schemas.openxmlformats.org/officeDocument/2006/relationships/chart"/>'
    )
    xml = chart_xml("barChart", t["titolo"], t["tabella"][0][1], t["punti"], [10, 20])
    with zipfile.ZipFile(path) as archive:
        items = {item.filename: archive.read(item) for item in archive.infolist()}
    body = items["word/document.xml"].decode()
    items["word/document.xml"] = body.replace("</w:p>", "</w:p>" + inline, 1).encode()
    rels = items["word/_rels/document.xml.rels"].decode()
    items["word/_rels/document.xml.rels"] = rels.replace(
        "</Relationships>", relation + "</Relationships>"
    ).encode()
    items["word/charts/chart1.xml"] = xml
    with zipfile.ZipFile(path, "w") as archive:
        for name, data in items.items():
            archive.writestr(name, data)


@pytest.mark.parametrize("language", LANGUAGES)
def test_grafico_in_word_resta_al_suo_posto(tmp_path, language):
    t = TESTI[language]
    source = tmp_path / "grafico.docx"
    make_docx_with_chart(source, t)

    body = convert_body(source, tmp_path)

    assert body == (
        f"{t['sezione']}\n\n"
        f"### Grafico: {t['titolo']}\n\nTipo: barre.\n\n"
        f"| Categoria | {t['tabella'][0][1]} |\n| --- | --- |\n"
        f"| {t['punti'][0]} | 10 |\n| {t['punti'][1]} | 20 |\n\n"
        f"{t['note']}\n"
    )


@pytest.mark.parametrize("language", LANGUAGES)
def test_grafico_a_dispersione_usa_i_valori_x(language):
    t = TESTI[language]
    xml = chart_xml(
        "scatterChart", t["titolo"], t["tabella"][0][1], [1, 2], [10, 20], tags=("xVal", "yVal")
    )

    result = to_markdown(parse_chart(xml))

    assert result == (
        f"### Grafico: {t['titolo']}\n\nTipo: dispersione.\n\n"
        f"| X | {t['tabella'][0][1]} |\n| --- | --- |\n| 1 | 10 |\n| 2 | 20 |\n\n"
    )


@pytest.mark.parametrize("language", LANGUAGES)
def test_titoli_degli_assi(language):
    t = TESTI[language]
    axes = [("catAx", "b", t["tabella"][0][0]), ("valAx", "l", t["tabella"][0][1])]
    xml = chart_xml("barChart", t["titolo"], t["sezione"], t["punti"], [1, 2], axes=axes)

    result = to_markdown(parse_chart(xml))

    assert result.startswith(
        f"### Grafico: {t['titolo']}\n\n"
        f"Tipo: barre. Asse orizzontale: {t['tabella'][0][0]}. "
        f"Asse verticale: {t['tabella'][0][1]}.\n\n"
    )


def test_grafico_combinato_ha_tutte_le_serie():
    plot = (
        f"<c:barChart>{series_xml('Ricavi', ['a', 'b'], [1, 2])}</c:barChart>"
        f"<c:lineChart>{series_xml('Margine', ['a', 'b'], [3, 4])}</c:lineChart>"
    )

    result = to_markdown(parse_chart(chart_space("Misto", plot)))

    assert result == (
        "### Grafico: Misto\n\nTipo: barre e linee.\n\n"
        "| Categoria | Ricavi | Margine |\n| --- | --- | --- |\n| a | 1 | 3 |\n| b | 2 | 4 |\n\n"
    )


@pytest.mark.parametrize("language", LANGUAGES)
def test_foglio_con_solo_un_grafico(tmp_path, language):
    t = TESTI[language]
    header = t["tabella"][0]
    source = tmp_path / "foglio_grafico.xlsx"
    make_chart_workbook(source, t)
    workbook = openpyxl.load_workbook(source)
    chart = BarChart()
    chart.title = t["sezione"].rstrip("? ")
    chart.add_data(
        Reference(workbook["Dati"], min_col=2, min_row=1, max_row=3), titles_from_data=True
    )
    chart.set_categories(Reference(workbook["Dati"], min_col=1, min_row=2, max_row=3))
    workbook.create_chartsheet(header[0]).add_chart(chart)
    workbook.save(source)

    body = convert_body(source, tmp_path)

    rows = f"| {t['punti'][0]} | 10 |\n| {t['punti'][1]} | 20 |\n"
    assert body.endswith(
        f"## {header[0]}\n\n### Grafico: {t['sezione'].rstrip('? ')}\n\nTipo: barre.\n\n"
        f"| Categoria | {header[1]} |\n| --- | --- |\n{rows}"
    )


def test_cache_senza_ptcount_si_legge_lo_stesso():
    xml = chart_xml("barChart", "T", "N", ["a", "b"], [1, 2]).replace(b'<c:ptCount val="2"/>', b"")

    result = to_markdown(parse_chart(xml))

    assert "| a | 1 |\n| b | 2 |" in result


def test_valori_oltre_il_ptcount_si_leggono_lo_stesso():
    xml = chart_xml("barChart", "T", "N", ["a", "b"], [1, 2]).replace(
        b'<c:ptCount val="2"/>', b'<c:ptCount val="1"/>'
    )

    result = to_markdown(parse_chart(xml))

    assert "| a | 1 |\n| b | 2 |" in result


BROKEN_CHART = (
    b'<c:chartSpace xmlns:c="http://schemas.openxmlformats.org/drawingml/2006/chart">'
    b"<c:chart/></c:chartSpace>"
)


def break_charts(path, folder):
    """Sostituisce i grafici dell'archivio con uno senza area di tracciamento."""
    with zipfile.ZipFile(path) as archive:
        items = {item.filename: archive.read(item) for item in archive.infolist()}
    for name in items:
        if name.startswith(f"{folder}/charts/chart") and name.endswith(".xml"):
            items[name] = BROKEN_CHART
    with zipfile.ZipFile(path, "w") as archive:
        for name, data in items.items():
            archive.writestr(name, data)


def test_grafico_rotto_in_excel_non_rovina_il_file(tmp_path):
    source = tmp_path / "rotto.xlsx"
    make_chart_workbook(source, TESTI["it"])
    break_charts(source, "xl")
    warnings = []

    body = convert_body(source, tmp_path, on_warning=warnings.append)

    assert "## Dati" in body and "Grafico" not in body
    assert len(warnings) == 1 and "«Dati»" in warnings[0] and "grafico" in warnings[0]


def test_grafico_rotto_in_word_non_rovina_il_file(tmp_path):
    t = TESTI["it"]
    source = tmp_path / "rotto.docx"
    make_docx_with_chart(source, t)
    break_charts(source, "word")
    warnings = []

    body = convert_body(source, tmp_path, on_warning=warnings.append)

    assert t["sezione"] in body and t["note"] in body and "Grafico" not in body
    assert len(warnings) == 1 and "grafico" in warnings[0].lower()


def test_grafico_rotto_in_powerpoint_non_rovina_il_file(tmp_path):
    t = TESTI["it"]
    source = tmp_path / "rotto.pptx"
    presentation = pptx.Presentation()
    slide = presentation.slides.add_slide(presentation.slide_layouts[5])
    slide.shapes.title.text = t["sezione"]
    data = CategoryChartData()
    data.categories = t["punti"]
    data.add_series("Serie", (1, 2))
    slide.shapes.add_chart(
        XL_CHART_TYPE.COLUMN_CLUSTERED, Inches(1), Inches(2), Inches(6), Inches(4), data
    )
    presentation.save(source)
    break_charts(source, "ppt")
    warnings = []

    body = convert_body(source, tmp_path, on_warning=warnings.append)

    assert body == f"## Slide 1: {t['sezione']}\n"
    assert len(warnings) == 1 and "Slide 1" in warnings[0]
