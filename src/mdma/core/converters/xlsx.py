"""Cartelle di lavoro Excel (.xlsx): una sezione per foglio, lette riga per riga."""

from collections.abc import Iterator
from datetime import datetime, time
from itertools import islice

import openpyxl

from mdma.core import markdown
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
    with reading(source), open(source.path, "rb") as stream:
        # data_only: i risultati delle formule salvati da Excel, non le formule.
        workbook = openpyxl.load_workbook(stream, read_only=True, data_only=True)
        has_data = False
        document.total = len(workbook.worksheets)
        for sheet in workbook.worksheets:
            # Le dimensioni dichiarate nel file a volte sono sbagliate.
            sheet.reset_dimensions()
            yield f"## {sheet.title}\n\n"
            rows = _rows(sheet)
            header = next(rows, None)
            if header is None:
                yield "(foglio vuoto)\n\n"
            else:
                has_data = True
                yield from _tables(sheet.title, header, rows, document.warnings)
            document.done += 1
        workbook.close()
        if not has_data:
            raise empty(source)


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


def _rows(sheet) -> Iterator[list[str]]:
    for cells in sheet.iter_rows():
        values = [_value(cell) for cell in cells]
        while values and not values[-1]:
            values.pop()
        if values:
            yield values


def _value(cell) -> str:
    value = cell.value
    if value is None:
        return ""
    if isinstance(value, bool):
        return "TRUE" if value else "FALSE"
    if isinstance(value, int | float):
        if "%" in (cell.number_format or ""):
            return f"{value * 100:.10g}%"
        return str(value) if isinstance(value, int) else f"{value:.15g}"
    if isinstance(value, datetime):
        return value.date().isoformat() if value.time() == time() else value.isoformat(" ")
    return str(value)
