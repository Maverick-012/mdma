"""Pulizia del testo: intestazioni, piè di pagina e numeri di pagina ripetuti.

Le pagine sono liste di elementi {"k": tipo, "t": testo, ...}.
"""

import re
import unicodedata
from collections.abc import Callable, Iterable, Iterator
from difflib import SequenceMatcher

EDGE = 2
"""Quante righe in cima e in fondo a ogni pagina possono essere una testata."""
MIN_PAGES = 3
MIN_KEY = 8
"""Righe più brevi (come «shell:») possono ripetersi senza essere testate."""
MIN_SHARE = 0.4
LONG_KEY = 20
"""Una testata lunga e già riconosciuta si toglie ovunque (tranne che in copertina)."""
SIMILAR = 0.82
MAX_GROUPS = 150
PAGE_NUMBER = re.compile(
    r"^\W*(?:(?:pag(?:ina|e)?|seite|p)\.?\s*)?(?:\d{1,4}|[ivxl]{1,6})\W*$", re.I
)


def _key(text: str) -> str:
    return re.sub(r"\W+", "", re.sub(r"\d+", "#", text.lower()))


def _edges(page: list[dict]) -> list[int]:
    indexes = [i for i, item in enumerate(page) if item["k"] == "line"]
    return sorted(set(indexes[:EDGE] + indexes[-EDGE:]))


def _same(key: str, header: str) -> bool:
    if key == header:
        return True
    shorter, longer = sorted((len(key), len(header)))
    if shorter < 0.55 * longer:
        return False
    matcher = SequenceMatcher(None, key, header, autojunk=False)
    # Controllo rapido: sotto questa soglia nessuna delle due regole può riuscire.
    if matcher.quick_ratio() < 0.6:
        return False
    if matcher.ratio() >= SIMILAR:
        return True
    # La lettura di una riga storta spesso ne perde l'inizio o la fine.
    if shorter < LONG_KEY:
        return False
    return sum(block.size for block in matcher.get_matching_blocks()) >= 0.85 * shorter


def find_running_lines(pages: Iterable[list[dict]]) -> Callable[[list[dict]], list[dict]]:
    """Esamina tutte le pagine e restituisce la funzione che ne pulisce una."""
    groups: list[list] = []  # [chiave, numero di pagine in cui compare]
    count = 0

    def matching(key: str):
        for group in groups:
            if _same(key, group[0]):
                return group
        return None

    first = None
    for page in pages:
        first = page if first is None else first
        count += 1
        seen = set()
        for index in _edges(page):
            key = _key(page[index]["t"])
            if len(key) < MIN_KEY:
                continue
            group = matching(key)
            if group is None:
                group = [key, 0]
                groups.append(group)
            if group[0] not in seen:
                group[1] += 1
                seen.add(group[0])
        # Una testata torna spesso: le righe viste una volta sola si possono dimenticare,
        # altrimenti i confronti crescono con il quadrato delle pagine.
        if len(groups) > MAX_GROUPS:
            groups[:] = [group for group in groups if group[1] > 1]

    needed = max(MIN_PAGES, count * MIN_SHARE)
    repeated = [group for group in groups if group[1] >= needed]

    def is_repeated(key: str) -> bool:
        return any(_same(key, header) for header, _ in repeated)

    cover = first

    def clean(page: list[dict]) -> list[dict]:
        edges = set(_edges(page))
        drop = set()
        for index, item in enumerate(page):
            if item["k"] != "line":
                continue
            text, key = item["t"], _key(item["t"])
            if index in edges:
                if PAGE_NUMBER.match(text.strip()) or is_repeated(key):
                    drop.add(index)
            elif page != cover and len(key) >= LONG_KEY and is_repeated(key):
                drop.add(index)
        return [item for index, item in enumerate(page) if index not in drop]

    return clean


def remove_running_lines(pages: list[list[dict]]) -> list[list[dict]]:
    clean = find_running_lines(pages)
    return [clean(page) for page in pages]


# Legature tipografiche sciolte, caratteri invisibili tolti, spazi speciali resi normali.
CHARACTERS = {
    ord(a): b
    for a, b in zip("\ufb00\ufb01\ufb02\ufb03\ufb04", ("ff", "fi", "fl", "ffi", "ffl"), strict=True)
}
CHARACTERS |= dict.fromkeys(map(ord, "\u00ad\u200b\u2060\ufeff"))
CHARACTERS |= dict.fromkeys(map(ord, "\u00a0\u202f"), " ")
CHARACTERS |= dict.fromkeys(i for i in range(32) if chr(i) not in "\t\n")


def tidy_lines(lines: Iterable[str]) -> Iterator[str]:
    """Pulizia comune a tutti i formati, una riga alla volta. Il codice resta com'è."""
    in_code = blank = started = False
    for line in lines:
        fence = line.startswith("```")
        if not (fence or in_code):
            line = unicodedata.normalize("NFC", line.rstrip("\n")).translate(CHARACTERS)
            # Due spazi finali in Markdown sono un a capo voluto.
            hard_break = line.endswith("  ") and line.strip()
            line = line.rstrip() + ("  " if hard_break else "")
            if not line:
                blank = started
                continue
            line += "\n"
        in_code ^= fence
        if blank:
            yield "\n"
        blank, started = False, True
        yield line
