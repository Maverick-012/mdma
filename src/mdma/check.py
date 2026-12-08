"""Controllo di ciò che serve oltre a Python: lo mostra lo script di avvio."""

import sys

from mdma.core.errors import OcrError
from mdma.core.ocr import default_engine
from mdma.core.options import LANGUAGES

NAMES = {"it": "italiano", "en": "inglese", "fr": "francese", "de": "tedesco"}


def ocr_status() -> int:
    """Codice di uscita per lo script di avvio: 0 tutto bene, 3 manca il motore, 4 una lingua."""
    engine = default_engine()
    if not engine.is_available():
        return 3
    try:
        return 0 if set(LANGUAGES) <= engine.languages() else 4
    except OcrError:
        return 4


def ocr_report() -> str:
    engine = default_engine()
    if not engine.is_available():
        return (
            f"Attenzione: {engine.name} non è installato. Tutto funziona, tranne la lettura "
            f"dei PDF scansionati.\n{engine.install_help()}"
        )
    try:
        installed = engine.languages()
    except OcrError as error:
        return f"Attenzione: {engine.name} è installato ma non si avvia.\n{error}"
    missing = [NAMES[code] for code in LANGUAGES if code not in installed]
    if missing:
        return (
            f"Attenzione: a {engine.name} mancano le lingue: {', '.join(missing)}.\n"
            f"{engine.install_help()}"
        )
    return (
        f"Lettura delle scansioni: {engine.name} pronto in italiano, inglese, francese e tedesco."
    )


if __name__ == "__main__":
    sys.stdout.reconfigure(errors="replace")
    print(ocr_report())
    sys.exit(ocr_status())
