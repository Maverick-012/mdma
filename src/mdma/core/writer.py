"""Scrittura del file .md con intestazione di metadati."""

import json
import os
import shutil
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
    for key, value in document.metadata.items():
        lines.append(f"{key}: {json.dumps(value, ensure_ascii=False)}")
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
    """Scrive il documento in UTF-8. Se qualcosa fallisce, non lascia file a metà.

    Il corpo si scrive per primo, in un file a parte: l'intestazione riporta dati (come la
    lingua) che alcuni convertitori scoprono solo leggendo.
    """

    def report() -> None:
        if on_progress and document.total:
            on_progress(document.done, document.total)

    temporaries = []
    try:
        for _ in range(2):
            handle, name = tempfile.mkstemp(dir=destination.parent, suffix=".tmp")
            os.close(handle)
            temporaries.append(Path(name))
        body, complete = temporaries
        with open(body, "w", encoding="utf-8", newline="\n") as output:
            last = "\n"
            for block in document.blocks:
                if block:
                    output.write(block)
                    last = block[-1]
                report()
            # Il generatore può avanzare ancora dopo l'ultimo blocco.
            report()
            if last != "\n":
                output.write("\n")
        with open(complete, "wb") as output, open(body, "rb") as content:
            output.write(_header(document, today or date.today()).encode("utf-8"))
            shutil.copyfileobj(content, output)
        os.replace(complete, destination)
    finally:
        for temporary in temporaries:
            temporary.unlink(missing_ok=True)
