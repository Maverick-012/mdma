"""Registro dei convertitori."""

from mdma.core.converters import CONVERTERS
from mdma.core.converters.base import Converter
from mdma.core.detect import Source
from mdma.core.errors import UnsupportedFormatError


class Registry:
    def __init__(self) -> None:
        self._converters: list[Converter] = []

    def register(self, converter: Converter) -> None:
        self._converters.append(converter)

    def find(self, source: Source) -> Converter:
        for converter in self._converters:
            if converter.accepts(source):
                return converter
        supported = ", ".join(sorted(e for c in self._converters for e in c.extensions))
        kind = (
            f"Il formato «{source.extension}»" if source.extension else "Un file senza estensione"
        )
        raise UnsupportedFormatError(f"{kind} non è supportato. Formati supportati: {supported}.")


def default_registry() -> Registry:
    registry = Registry()
    for converter in CONVERTERS:
        registry.register(converter())
    return registry
