"""Interfaccia comune a tutti i convertitori."""

from typing import Protocol

from mdma.core.detect import Source
from mdma.core.document import Document


class Converter(Protocol):
    extensions: tuple[str, ...]
    """Estensioni gestite, minuscole e con il punto: servono ai messaggi per l'utente."""

    def accepts(self, source: Source) -> bool: ...

    def convert(self, source: Source) -> Document: ...
