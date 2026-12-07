"""Piccoli aiuti per scrivere Markdown, comuni ai convertitori."""

from collections.abc import Sequence


def table_cell(text: str) -> str:
    text = text.strip().replace("\\", "\\\\").replace("|", "\\|")
    return "<br>".join(text.splitlines())


def table(header: Sequence[str], rows: Sequence[Sequence[str]]) -> str:
    """Tabella Markdown. Le righe più corte vengono completate con celle vuote."""
    width = max(len(row) for row in (header, *rows))

    def line(cells: Sequence[str]) -> str:
        padded = [table_cell(cell) for cell in cells] + [""] * (width - len(cells))
        return "| " + " | ".join(padded) + " |\n"

    separator = "| " + " | ".join(["---"] * width) + " |\n"
    return line(header) + separator + "".join(line(row) for row in rows) + "\n"
