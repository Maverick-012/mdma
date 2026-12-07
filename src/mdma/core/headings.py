"""Titoli nelle pagine lette con l'OCR, dove non si conosce il carattere usato.

Due indizi: la numerazione («7.1.1 ...», «Capitolo 3») e l'altezza delle lettere. Il solo
maiuscolo non basta: nelle figure ci sono molte scritte maiuscole.
"""

import re

CHAPTER = re.compile(
    r"^(?:capitolo|chapter|chapitre|kapitel|esercitazione|lezione|appendice|appendix|annexe|"
    r"anhang|parte|part|partie|teil)\s+(?:n\s*[.°º]?\s*)?(?:\d{1,3}|[IVXL]{1,5})\.?"
    r"(?:\s*[:\-–—]\s*\S.*)?$",
    re.IGNORECASE,
)
SECTION = re.compile(r"^([1-9]\d?(?:\.\d{1,2}){1,3})\.?\s+([A-ZÀ-ÖØ-Þ][^\W\d_]{2,}.*)$")
FRONT_MATTER = frozenset(
    """prefazione indice introduzione conclusioni bibliografia sommario ringraziamenti
    preface contents introduction conclusions bibliography references acknowledgements
    préface sommaire conclusion bibliographie remerciements
    vorwort inhalt einleitung fazit literaturverzeichnis""".split()
)
MAX_LENGTH = 90
LARGE = 1.35
HUGE = 1.7
INTERFACE_SIGNS = re.compile(r"[\[\]{}|=<>_@\\,]")
"""Tipici di finestre, menu e comandi dentro le figure, non dei titoli."""


def _from_text(text: str, ratio: float) -> int:
    if len(text) > MAX_LENGTH or ".." in text or "=" in text or "\\" in text:
        return 0
    # Una riga che finisce con un numero staccato è di solito una voce dell'indice.
    toc_entry = re.search(r"\D\s+\d{1,3}$", text) is not None
    if CHAPTER.match(text):
        is_number_only = re.search(r"(?:\d{1,3}|[IVXL]{1,5})\.?$", text) and ":" not in text
        return 0 if toc_entry and not is_number_only else 1
    if (match := SECTION.match(text)) and not toc_entry and text[-1] not in ".,;:":
        return match.group(1).count(".") + 1
    if text.lower() in FRONT_MATTER and (text.isupper() or ratio >= 1.2):
        return 1
    return 0


def _from_size(text: str, ratio: float) -> int:
    words = re.findall(r"[^\W\d_]{3,}", text)
    letters = sum(character.isalpha() for character in text)
    if ratio < LARGE or len(words) < 2 or len(text) > MAX_LENGTH or text[-1] in ".,;":
        return 0
    if not text[0].isupper() or INTERFACE_SIGNS.search(text):
        return 0
    if letters < 0.7 * len(text.replace(" ", "")):
        return 0
    return 1 if ratio >= HUGE else 2


def _is_caps_title(text: str) -> bool:
    return (
        len(text) <= MAX_LENGTH
        and text.isupper()
        and re.fullmatch(r"[^\W\d_]+(?:[ '’\-]+[^\W\d_]+)*", text) is not None
    )


def count_numbered(items: list[dict]) -> int:
    """Quanti titoli si riconoscono dalla numerazione."""
    return sum(1 for item in items if item["k"] == "line" and _from_text(item["t"].strip(), 0) > 0)


def mark_headings(items: list[dict], body_height: float, use_size: bool = True) -> list[dict]:
    """Aggiunge `level` alle righe che sono titoli e le separa in paragrafi propri."""
    result: list[dict] = []
    chapter = None  # titolo di capitolo a cui si possono ancora attaccare righe maiuscole
    paragraph = 0
    previous = None
    for item in items:
        if item["k"] != "line":
            level, text = 0, item["t"]
        else:
            text = item["t"].strip()
            ratio = item.get("h", 0) / body_height if body_height else 0
            level = _from_text(text, ratio)
            if chapter is not None and not level and _is_caps_title(text):
                joiner = " " if chapter.get("extended") or ":" in chapter["t"] else ": "
                chapter["t"] += joiner + text
                chapter["extended"] = True
                continue
            if use_size:
                level = level or _from_size(text, ratio)

        new_paragraph = previous is None or item["p"] != previous["p"]
        if level or new_paragraph or (result and result[-1].get("level")):
            paragraph += 1
        previous = item
        marked = {**item, "p": paragraph}
        if level:
            marked["level"] = level
        result.append(marked)
        chapter = marked if level == 1 and CHAPTER.match(text) else None

    for item in result:
        item.pop("extended", None)
    return result
