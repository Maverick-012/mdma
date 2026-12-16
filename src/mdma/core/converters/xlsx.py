"""Cartelle di lavoro Excel (.xlsx): una sezione per foglio, lette riga per riga."""

import re
from collections import Counter
from collections.abc import Iterator
from datetime import datetime, time
from itertools import islice

import openpyxl
from openpyxl.utils import column_index_from_string

from mdma.core import markdown
from mdma.core.converters.charts import sheet_charts, to_markdown
from mdma.core.converters.office import empty, reading
from mdma.core.detect import Source
from mdma.core.document import Document

ROWS_PER_TABLE = 500


class XlsxConverter:
    extensions = (".xlsx", ".xlsm")

    def accepts(self, source: Source) -> bool:
        return source.extension in self.extensions

    def convert(self, source: Source) -> Document:
        document = Document(title=source.path.stem, source=source.path.name, blocks=[])
        document.blocks = _sheets(source, document)
        return document


def _sheets(source: Source, document: Document) -> Iterator[str]:
    with (
        reading(source),
        open(source.path, "rb") as stream,
        open(source.path, "rb") as second,
    ):
        # I risultati salvati da Excel; le formule servono quando il risultato manca.
        workbook = openpyxl.load_workbook(stream, read_only=True, data_only=True)
        formulas = openpyxl.load_workbook(second, read_only=True)
        charts = sheet_charts(source.path)
        has_data = False
        document.total = len(workbook.sheetnames)
        worksheets = {sheet.title: sheet for sheet in workbook.worksheets}
        formula_sheets = {sheet.title: sheet for sheet in formulas.worksheets}
        for name in workbook.sheetnames:
            if name not in worksheets:
                # Un foglio che contiene solo un grafico.
                yield f"## {name}\n\n"
                for text in _chart_blocks(workbook, name, charts.get(name, []), document.warnings):
                    has_data = True
                    yield text
                document.done += 1
                continue
            sheet, formula_sheet = worksheets[name], formula_sheets[name]
            # Le dimensioni dichiarate nel file a volte sono sbagliate.
            sheet.reset_dimensions()
            formula_sheet.reset_dimensions()
            yield f"## {sheet.title}\n\n"
            unsaved: Counter = Counter()
            rows = _rows(sheet, formula_sheet, unsaved)
            header = next(rows, None)
            if header is None:
                yield "(foglio vuoto)\n\n"
            else:
                has_data = True
                yield from _tables(sheet.title, header, rows, document.warnings)
            yield from _chart_blocks(
                workbook, sheet.title, charts.get(sheet.title, []), document.warnings
            )
            if total := unsaved["formule"]:
                count = "1 formula" if total == 1 else f"{total} formule"
                document.warnings.append(
                    f"Foglio «{sheet.title}»: {count} senza risultato salvato, ho scritto la "
                    "formula. Apri il file con Excel e salvalo per avere i valori."
                )
            document.done += 1
        workbook.close()
        formulas.close()
        if not has_data:
            raise empty(source)


def _chart_blocks(workbook, title, charts, warnings) -> Iterator[str]:
    for chart in charts:
        text = to_markdown(chart, lambda formula: _cells(workbook, formula))
        if text:
            yield text
        else:
            warnings.append(
                f"Foglio «{title}»: il grafico «{chart.title}» non ha valori che io possa "
                "leggere, quindi non l'ho convertito. Apri il file con Excel e salvalo per "
                "avere i valori."
            )


def _cells(workbook, formula: str) -> list[str]:
    """I valori delle celle indicate da un riferimento come «Dati!$B$2:$B$5»."""
    match = re.fullmatch(
        r"(?:'((?:[^']|'')+)'|([^!']+))!\$?([A-Z]+)\$?(\d+)(?::\$?([A-Z]+)\$?(\d+))?", formula
    )
    if not match:
        return []
    quoted, plain, col1, row1, col2, row2 = match.groups()
    name = quoted.replace("''", "'") if quoted else plain
    if name not in workbook.sheetnames:
        return []
    sheet = workbook[name]
    sheet.reset_dimensions()
    rows = sheet.iter_rows(
        min_row=int(row1),
        max_row=int(row2 or row1),
        min_col=column_index_from_string(col1),
        max_col=column_index_from_string(col2 or col1),
    )
    return [_value(cell) for row in rows for cell in row]


def _tables(title, header, rows, warnings) -> Iterator[str]:
    # itertools.batched farebbe lo stesso, ma esiste solo da Python 3.12.
    batches = iter(lambda: list(islice(rows, ROWS_PER_TABLE)) or None, None)
    current = next(batches, [])
    following = next(batches, None)
    split = following is not None
    total = count = 0
    while current is not None:
        if split:
            yield f"### Righe {total + 1}-{total + len(current)}\n\n"
        yield markdown.table(header, current)
        total += len(current)
        count += 1
        current, following = following, next(batches, None)
    if split:
        warning = f"Il foglio «{title}» è grande ({total} righe): l'ho diviso in {count} tabelle."
        warnings.append(warning)
        yield f"> {warning}\n\n"


def _rows(sheet, formula_sheet, unsaved: Counter) -> Iterator[list[str]]:
    for cells, formulas in zip(sheet.iter_rows(), formula_sheet.iter_rows(), strict=True):
        values = [_value(cell) for cell in cells]
        for index, (cell, formula) in enumerate(zip(cells, formulas, strict=True)):
            # Un risultato «stringa vuota» salvato ha tipo «str»: quello è giusto così.
            if cell.value is None and cell.data_type != "str" and formula.data_type == "f":
                values[index] = str(getattr(formula.value, "text", formula.value))
                unsaved["formule"] += 1
        while values and not values[-1]:
            values.pop()
        if values:
            yield values


def _number(value: int | float, number_format: str) -> str:
    # Il testo tra virgolette o dopo «\\» è scritto così com'è, non è un comando.
    commands = re.sub(r'"[^"]*"|\\.', "", number_format)
    if "%" in commands:
        return f"{value * 100:.10g}%"
    text = str(value) if isinstance(value, int) else f"{value:.15g}"
    # Codici con zeri iniziali, come i CAP.
    if re.fullmatch("0{2,}", commands) and value == int(value) and value >= 0:
        text = str(int(value)).zfill(len(commands))
    if re.search(r'"\s*%\s*"|\\%', number_format):
        text += "%"
    return text


def _value(cell) -> str:
    value = cell.value
    if value is None:
        return ""
    if isinstance(value, bool):
        return "TRUE" if value else "FALSE"
    if isinstance(value, int | float):
        return _number(value, (cell.number_format or "").split(";")[0])
    if isinstance(value, datetime):
        return value.date().isoformat() if value.time() == time() else value.isoformat(" ")
    return str(value)
