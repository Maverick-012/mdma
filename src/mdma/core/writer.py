"""Scrittura del file .md con intestazione di metadati."""

import json
import os
import tempfile
from collections.abc import Callable
from datetime import date
from pathlib import Path

from mdma.core.document import Document


def _header(document: Document, today: date) -> str:
    # Una stringa JSON è anche una stringa YAML valida: virgolette e ":" restano sicuri.
    lines = [
        "---",
        f"titolo: {json.dumps(document.title, ensure_ascii=False)}",
        f"fonte: {json.dumps(document.source, ensure_ascii=False)}",
    ]
    if document.language:
        lines.append(f"lingua: {document.language}")
    lines.append(f"data: {today.isoformat()}")
    if document.pages is not None:
        lines.append(f"pagine: {document.pages}")
    lines.append("---")
    return "\n".join(lines) + "\n\n"


def write_markdown(
    document: Document,
    destination: Path,
    today: date | None = None,
    on_progress: Callable[[int, int], None] | None = None,
) -> None:
    """Scrive il documento in UTF-8. Se qualcosa fallisce, non lascia file a metà."""
    handle, temporary = tempfile.mkstemp(dir=destination.parent, suffix=".tmp")
    try:
        with open(handle, "w", encoding="utf-8", newline="\n") as output:
            output.write(_header(document, today or date.today()))
            last = "\n"
            for block in document.blocks:
                if block:
                    output.write(block)
                    last = block[-1]
                if on_progress and document.total:
                    on_progress(document.done, document.total)
            # Il generatore può avanzare ancora dopo l'ultimo blocco.
            if on_progress and document.total:
                on_progress(document.done, document.total)
            if last != "\n":
                output.write("\n")
        os.replace(temporary, destination)
    finally:
        Path(temporary).unlink(missing_ok=True)
