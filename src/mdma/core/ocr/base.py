"""Interfaccia comune ai motori OCR."""

from typing import Protocol

from PIL import Image


class OcrEngine(Protocol):
    name: str

    def is_available(self) -> bool: ...

    def languages(self) -> set[str]:
        """Codici (it, en, fr, de) delle lingue installate."""
        ...

    def install_help(self) -> str: ...

    def recognize(self, image: Image.Image, languages: tuple[str, ...]) -> list[dict]:
        """Righe in ordine di lettura: {"k": "line", "t": testo, "s": 0, "p": paragrafo}."""
        ...
