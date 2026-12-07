"""Nomi di file sicuri su tutti i sistemi."""

import os
import re

MAX_STEM = 115
_RESERVED = re.compile(r"(?i)^(con|prn|aux|nul|com\d|lpt\d)$")


def safe_name(name: str) -> str:
    """Nome di file senza percorsi né caratteri vietati su Windows."""
    name = name.replace("\\", "/").rsplit("/", 1)[-1]
    name = re.sub(r'[<>:"|?*\x00-\x1f]', "_", name).strip(" .")
    if not name:
        return "documento"
    stem, extension = os.path.splitext(name)
    # Un «punto» seguito da spazi non è un'estensione (succede nei titoli).
    if " " in extension or len(extension) > 10:
        stem, extension = name, ""
    if _RESERVED.match(stem):
        stem = f"_{stem}"
    return stem[:MAX_STEM].rstrip(" .") + extension
