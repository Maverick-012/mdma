"""Struttura interna comune prodotta da tutti i convertitori."""

from collections.abc import Iterable
from dataclasses import dataclass, field


@dataclass
class Document:
    """Un documento pronto da scrivere.

    `blocks` sono pezzi di Markdown, da concatenare così come sono. Può essere
    un generatore: i file grandi non vanno mai tenuti interi in memoria.
    """

    title: str
    source: str
    blocks: Iterable[str]
    language: str | None = None
    pages: int | None = None
    done: int = 0
    total: int | None = None
    """Avanzamento (slide, fogli...), aggiornato dal generatore. `None`: non misurabile."""
    warnings: list[str] = field(default_factory=list)
    """Avvisi per l'utente. Con `blocks` generatore sono completi solo a fine scrittura."""
