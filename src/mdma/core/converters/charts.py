"""Grafici dei file Office: si leggono dall'XML e si scrivono come tabelle Markdown."""

import io
import posixpath
import re
import zipfile
from collections.abc import Callable
from dataclasses import dataclass, field
from typing import BinaryIO
from xml.etree import ElementTree as ET

from lxml import etree

from mdma.core import markdown

NS = {
    "c": "http://schemas.openxmlformats.org/drawingml/2006/chart",
    "a": "http://schemas.openxmlformats.org/drawingml/2006/main",
    "x": "http://schemas.openxmlformats.org/spreadsheetml/2006/main",
    "w": "http://schemas.openxmlformats.org/wordprocessingml/2006/main",
    "r": "http://schemas.openxmlformats.org/officeDocument/2006/relationships",
    "p": "http://schemas.openxmlformats.org/package/2006/relationships",
}
RELATIONSHIP_ID = f"{{{NS['r']}}}id"

KINDS = {
    "barChart": "barre",
    "bar3DChart": "barre",
    "lineChart": "linee",
    "line3DChart": "linee",
    "pieChart": "torta",
    "pie3DChart": "torta",
    "areaChart": "area",
    "area3DChart": "area",
    "doughnutChart": "ciambella",
    "radarChart": "radar",
    "scatterChart": "dispersione",
    "bubbleChart": "bolle",
}
# Nei grafici a dispersione e a bolle la prima colonna non sono categorie ma valori X.
NUMERIC_X = ("scatterChart", "bubbleChart")
HORIZONTAL = ("b", "t")

# Dato un riferimento come «Dati!$B$2:$B$5», dà i valori delle celle.
Lookup = Callable[[str], list[str]]


@dataclass
class Ref:
    formula: str
    values: list[str] | None  # None se il file non ha i valori salvati


@dataclass
class Series:
    name: Ref | None
    categories: Ref | None
    values: Ref | None


@dataclass
class Chart:
    kind: str
    title: str
    series: list[Series] = field(default_factory=list)
    first_column: str = "Categoria"
    horizontal_axis: str = ""
    vertical_axis: str = ""


def sheet_charts(path) -> dict[str, list[Chart]]:
    """I grafici di una cartella di lavoro Excel, per nome di foglio."""
    result: dict[str, list[Chart]] = {}
    with zipfile.ZipFile(path) as archive:
        workbook = ET.fromstring(archive.read("xl/workbook.xml"))
        sheets = _relationships(archive, "xl/workbook.xml")
        for sheet in workbook.iterfind(".//x:sheet", NS):
            _, sheet_part = sheets.get(sheet.get(RELATIONSHIP_ID), (None, None))
            if sheet_part is None:
                continue
            for kind, drawing_part in _relationships(archive, sheet_part).values():
                if kind.endswith("/drawing"):
                    result.setdefault(sheet.get("name"), []).extend(
                        _drawing_charts(archive, drawing_part)
                    )
    return result


def _relationships(archive, part) -> dict[str, tuple[str, str]]:
    """Le relazioni di un file dell'archivio: id -> (tipo, file di destinazione)."""
    folder, name = posixpath.split(part)
    rels_name = posixpath.join(folder, "_rels", name + ".rels")
    if rels_name not in archive.namelist():
        return {}
    result = {}
    for rel in ET.fromstring(archive.read(rels_name)).iterfind("p:Relationship", NS):
        target = rel.get("Target")
        if target.startswith("/"):
            target = target.lstrip("/")
        else:
            target = posixpath.normpath(posixpath.join(folder, target))
        result[rel.get("Id")] = (rel.get("Type"), target)
    return result


def _drawing_charts(archive, drawing_part) -> list[Chart]:
    relations = _relationships(archive, drawing_part)
    drawing = ET.fromstring(archive.read(drawing_part))
    charts = []
    for reference in drawing.iterfind(".//c:chart", NS):
        _, chart_part = relations.get(reference.get(RELATIONSHIP_ID), (None, None))
        if chart_part is not None:
            charts.append(parse_chart(archive.read(chart_part)))
    return charts


def label(chart: Chart) -> str:
    """Per i messaggi: «il grafico «Vendite»», oppure «un grafico» se non ha titolo."""
    return f"il grafico «{chart.title}»" if chart.title else "un grafico"


def parse_chart(xml: bytes) -> Chart:
    """Il grafico letto dall'XML. Se è fatto in modo imprevisto, un grafico vuoto.

    Un grafico che non si capisce non deve far fallire l'intero documento: senza valori
    verrà saltato, con un avviso.
    """
    try:
        return _parse_chart(xml)
    except (ET.ParseError, AttributeError, TypeError, KeyError, IndexError, ValueError):
        return Chart(kind="", title="")


def _parse_chart(xml: bytes) -> Chart:
    root = ET.fromstring(xml)
    plot = root.find(".//c:plotArea", NS)
    tags = [child.tag.rsplit("}", 1)[1] for child in plot]
    kinds = [tag for tag in tags if tag.endswith("Chart")]
    labels = list(dict.fromkeys(KINDS.get(kind, "altro") for kind in kinds))
    chart = Chart(kind=" e ".join(labels), title=_title(root.find("c:chart/c:title", NS)))
    if kinds and all(kind in NUMERIC_X for kind in kinds):
        chart.first_column = "X"
    for kind in kinds:
        for element in plot.iterfind(f"c:{kind}/c:ser", NS):
            chart.series.append(
                Series(
                    name=_ref(element.find("c:tx", NS)),
                    categories=_ref(_first(element, "cat", "xVal")),
                    values=_ref(_first(element, "val", "yVal")),
                )
            )
    for axis in plot.iterfind("*[c:axPos]", NS):
        title = _title(axis.find("c:title", NS))
        if not title:
            continue
        if axis.find("c:axPos", NS).get("val") in HORIZONTAL:
            chart.horizontal_axis = title
        else:
            chart.vertical_axis = title
    return chart


def _first(element, *names):
    """Il primo figlio che esiste tra quelli indicati (c:cat oppure c:xVal, ...)."""
    for name in names:
        found = element.find(f"c:{name}", NS)
        if found is not None:
            return found
    return None


def _title(element) -> str:
    if element is None:
        return ""
    return "".join(text.text or "" for text in element.iterfind(".//a:t", NS)).strip()


def _ref(parent) -> Ref | None:
    if parent is None:
        return None
    for tag in ("strRef", "numRef"):
        element = parent.find(f"c:{tag}", NS)
        if element is not None:
            break
    else:
        return None
    formula = element.findtext("c:f", default="", namespaces=NS)
    cache = element.find("c:strCache", NS)
    if cache is None:
        cache = element.find("c:numCache", NS)
    if cache is None:
        return Ref(formula, None)
    # Alcuni programmi non scrivono ptCount, o ne scrivono uno più piccolo dei punti.
    points = {
        int(point.get("idx")): point.findtext("c:v", default="", namespaces=NS)
        for point in cache.iterfind("c:pt", NS)
    }
    declared = cache.find("c:ptCount", NS)
    count = max(
        int(declared.get("val")) if declared is not None else 0, max(points, default=-1) + 1
    )
    return Ref(formula, [points.get(index, "") for index in range(count)])


def to_markdown(chart: Chart, lookup: Lookup | None = None) -> str:
    """Titolo, tipo e tabella dei valori del grafico. Vuoto se non ci sono valori."""
    heading = f"### Grafico: {chart.title}" if chart.title else "### Grafico"
    names = []
    columns = []
    for number, series in enumerate(chart.series, 1):
        name = _resolve(series.name, lookup)
        names.append(name[0] if name else f"Serie {number}")
        columns.append(_resolve(series.values, lookup))
    if not any(columns):
        return ""
    categories = next(
        (found for s in chart.series if (found := _resolve(s.categories, lookup))), []
    )
    rows = []
    for index in range(max(len(categories), *(len(column) for column in columns))):
        label = categories[index] if index < len(categories) else str(index + 1)
        rows.append([label, *(c[index] if index < len(c) else "" for c in columns)])
    table = markdown.table([chart.first_column, *names], rows)
    details = f"Tipo: {chart.kind}."
    if chart.horizontal_axis:
        details += f" Asse orizzontale: {chart.horizontal_axis}."
    if chart.vertical_axis:
        details += f" Asse verticale: {chart.vertical_axis}."
    return f"{heading}\n\n{details}\n\n{table}"


def with_chart_markers(stream: BinaryIO) -> tuple[BinaryIO, list[Chart]]:
    """Un .docx in cui ogni grafico è sostituito da un segnaposto, e i grafici trovati.

    mammoth ignora i grafici: così restano al loro posto nel testo e si rimettono dopo.
    """
    word = f"{{{NS['w']}}}"
    with zipfile.ZipFile(stream) as archive:
        content = archive.read("word/document.xml")
        if b"drawingml/2006/chart" not in content:
            stream.seek(0)
            return stream, []
        relations = _relationships(archive, "word/document.xml")
        root = etree.fromstring(content, etree.XMLParser(resolve_entities=False, no_network=True))
        charts = []
        for reference in list(root.iter(f"{{{NS['c']}}}chart")):
            _, part = relations.get(reference.get(RELATIONSHIP_ID), (None, None))
            ancestors = reference.iterancestors(f"{word}drawing")
            drawing = next(ancestors, None)
            if part is None or drawing is None:
                continue
            charts.append(parse_chart(archive.read(part)))
            marker = etree.Element(f"{word}t")
            marker.text = f"MDMAGRAFICO{len(charts)}X"
            marker.tail = drawing.tail
            drawing.getparent().replace(drawing, marker)
        copy = io.BytesIO()
        with zipfile.ZipFile(copy, "w") as output:
            for item in archive.infolist():
                data = etree.tostring(root) if item.filename == "word/document.xml" else None
                output.writestr(item, archive.read(item) if data is None else data)
    copy.seek(0)
    return copy, charts


def place_charts(text: str, charts: list[Chart], warnings: list[str]) -> str:
    """Rimette i grafici al posto dei segnaposto lasciati da with_chart_markers."""

    def replace(match: re.Match) -> str:
        chart = charts[int(match.group(1)) - 1]
        result = to_markdown(chart)
        if not result:
            warnings.append(
                f"{label(chart).capitalize()} non ha valori che io possa leggere, "
                "quindi non l'ho convertito."
            )
        return f"\n\n{result.strip()}\n\n" if result else ""

    return re.sub(r"MDMAGRAFICO(\d+)X", replace, text)


def _resolve(ref: Ref | None, lookup: Lookup | None) -> list[str]:
    if ref is None:
        return []
    if ref.values is not None:
        return ref.values
    return lookup(ref.formula) if lookup and ref.formula else []
