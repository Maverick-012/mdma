"""Struttura interna comune prodotta da tutti i convertitori."""

from collections.abc import Callable, Iterable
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
    filename: str | None = None
    """Nome (senza estensione) del .md, quando non c'è un file di partenza."""
    metadata: dict[str, str] = field(default_factory=dict)
    """Voci in più per l'intestazione, per esempio canale e durata di un video."""
    pages: int | None = None
    done: int = 0
    total: int | None = None
    """Avanzamento (slide, fogli...), aggiornato dal generatore. `None`: non misurabile."""
    on_saved: list[Callable[[], None]] = field(default_factory=list)
    """Da eseguire solo dopo che il risultato è stato salvato."""
    warnings: list[str] = field(default_factory=list)
    """Avvisi per l'utente. Con `blocks` generatore sono completi solo a fine scrittura."""
