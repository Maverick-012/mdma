"""Scelte dell'utente che accompagnano il file fino al convertitore."""

from dataclasses import dataclass

from mdma.core.errors import InvalidOptionError

LANGUAGES = ("it", "en", "fr", "de")
OCR_MODES = ("auto", "force", "off")


@dataclass(frozen=True)
class Options:
    languages: tuple[str, ...] = ()
    """Vuoto: rilevamento automatico."""
    ocr: str = "auto"
    pages: str | None = None
    """Per esempio «1-10,15». `None`: tutte."""
    split: bool = False
    """Un file per capitolo invece di un file unico."""
    workers: int | None = None
    """Pagine lette insieme dall'OCR. `None`: in base al computer."""


def parse_languages(text: str | None) -> tuple[str, ...]:
    if text is None or text.strip().lower() in ("", "auto"):
        return ()
    chosen = tuple(dict.fromkeys(part.strip().lower() for part in text.split(",")))
    if any(code not in LANGUAGES for code in chosen):
        raise InvalidOptionError(
            f"Lingua «{text}» non valida. Scegli tra {', '.join(LANGUAGES)} oppure auto."
        )
    return chosen


def parse_pages(text: str | None, count: int) -> list[int]:
    """Indici (da 0) delle pagine richieste, in ordine e senza doppioni."""
    if text is None:
        return list(range(count))
    invalid = InvalidOptionError(
        f"Intervallo di pagine «{text}» non valido: il documento ha {count} pagine. "
        "Scrivi per esempio 1-10 oppure 3,5,8-12."
    )
    chosen: set[int] = set()
    for part in text.split(","):
        first, dash, last = (piece.strip() for piece in part.partition("-"))
        if not first.isdigit() or (last and not last.isdigit()):
            raise invalid
        start = int(first)
        end = int(last) if last else (count if dash else start)
        if not 1 <= start <= end <= count:
            raise invalid
        chosen.update(range(start - 1, end))
    return sorted(chosen)
