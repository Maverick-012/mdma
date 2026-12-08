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
RECENT = 40
"""Quante righe viste una volta sola si tengono come candidate."""
PAGE_NUMBER = re.compile(r"^\W*(?:(?:pag(?:ina|e)?|seite|p)\.?\s*)?(\d{1,4}|[ivxl]{1,6})\W*$", re.I)
ROMAN = {"i": 1, "v": 5, "x": 10, "l": 50}


def _key(text: str) -> str:
    """Solo le lettere: le cifre si confrontano a parte."""
    return re.sub(r"[\W\d_]+", "", text.lower())


def _trigrams(key: str) -> set[str]:
    return {key[i : i + 3] for i in range(len(key) - 2)}


def _numbers(text: str) -> tuple[list[int], list[bool]]:
    """I numeri di una riga e, per ciascuno, se sta all'inizio o alla fine."""
    found = list(re.finditer(r"\d+", text))
    edge = [
        not any(c.isalpha() for c in text[: m.start()])
        or not any(c.isalpha() for c in text[m.end() :])
        for m in found
    ]
    return [int(m.group()) for m in found], edge


def _page_number(text: str) -> int | None:
    match = PAGE_NUMBER.match(text.strip())
    if not match:
        return None
    value = match.group(1).lower()
    if value.isdigit():
        return int(value)
    total = 0
    for letter, following in zip(value, value[1:] + " ", strict=True):
        sign = -1 if ROMAN[letter] < ROMAN.get(following, 0) else 1
        total += sign * ROMAN[letter]
    return total


def _edges(page: list[dict]) -> list[int]:
    indexes = [i for i, item in enumerate(page) if item["k"] == "line"]
    return sorted(set(indexes[:EDGE] + indexes[-EDGE:]))


def _same(key: str, header: str) -> bool:
    if key == header:
        return True
    shorter, longer = sorted((len(key), len(header)))
    if shorter < 0.55 * longer:
        return False
    # Scarto rapido: due frasi diverse hanno pochi gruppi di tre lettere in comune.
    first, second = _trigrams(key), _trigrams(header)
    if len(first & second) < 0.35 * min(len(first), len(second)):
        return False
    matcher = SequenceMatcher(None, key, header, autojunk=False)
    if matcher.quick_ratio() < 0.6:
        return False
    if matcher.ratio() >= SIMILAR:
        return True
    # La lettura di una riga storta spesso ne perde l'inizio o la fine.
    if shorter < LONG_KEY:
        return False
    return sum(block.size for block in matcher.get_matching_blocks()) >= 0.85 * shorter


def _like_a_header(seen: list[tuple]) -> bool:
    """Una testata non ha cifre, o ha cifre fisse, o il numero di pagina a un'estremità.

    Righe con importi, date o codici diversi su ogni pagina sono contenuto e restano.
    """
    numbered = [item for item in seen if item[1]]
    if len(numbered) <= 0.4 * len(seen):
        return True
    length = max(len(item[1]) for item in numbered)
    for position in range(length):
        column = [
            (page, values[position], edges[position])
            for page, values, edges in numbered
            if len(values) == length
        ]
        if len({value for _, value, _ in column}) <= 1:
            continue
        if not all(edge for _, _, edge in column):
            return False
        wrong = sum(
            not 0 <= later - value <= 2 * (next_page - page) + 1
            for (page, value, _), (next_page, later, _) in zip(column, column[1:], strict=False)
        )
        if wrong > 0.1 * len(column):
            return False
    return True


def find_running_lines(pages: Iterable[list[dict]]) -> Callable[[list[dict]], list[dict]]:
    """Esamina tutte le pagine e restituisce la funzione che ne pulisce una."""
    groups: dict[str, list] = {}  # chiave -> [(pagina, numeri, ai margini)]
    frequent: list[str] = []
    recent: list[str] = []
    alone: list[tuple[int, int]] = []  # (pagina, numero isolato)
    count = 0
    first = None

    def matching(key: str) -> str | None:
        if key in groups:
            return key
        return next((other for other in (*frequent, *recent) if _same(key, other)), None)

    for page in pages:
        first = page if first is None else first
        seen = set()
        for index in _edges(page):
            text = page[index]["t"]
            if (number := _page_number(text)) is not None:
                alone.append((count, number))
                continue
            key = _key(text)
            if len(key) < MIN_KEY:
                continue
            found = matching(key)
            if found is None:
                groups[key] = [(count, *_numbers(text))]
                recent.append(key)
                if len(recent) > RECENT:
                    # Una testata torna spesso: le righe mai ripetute si dimenticano.
                    old = recent.pop(0)
                    if len(groups.get(old, ())) == 1:
                        del groups[old]
                seen.add(key)
            elif found not in seen:
                seen.add(found)
                groups[found].append((count, *_numbers(text)))
                if len(groups[found]) == 2:
                    frequent.append(found)
                    if found in recent:
                        recent.remove(found)
        count += 1

    needed = max(MIN_PAGES, count * MIN_SHARE)
    repeated = [
        key for key, found in groups.items() if len(found) >= needed and _like_a_header(found)
    ]

    # Un numero isolato è un numero di pagina solo se cresce insieme alle pagine.
    offsets = [value - page for page, value in alone]
    numbers = {
        value
        for page, value in alone
        if sum(abs(value - page - other) <= 2 for other in offsets) >= MIN_PAGES
    }

    def is_repeated(key: str) -> bool:
        return len(key) >= MIN_KEY and any(_same(key, header) for header in repeated)

    def clean(page: list[dict]) -> list[dict]:
        edges = set(_edges(page))
        drop = set()
        for index, item in enumerate(page):
            if item["k"] != "line":
                continue
            key = _key(item["t"])
            if index in edges:
                if _page_number(item["t"]) in numbers or is_repeated(key):
                    drop.add(index)
            elif page != first and len(key) >= LONG_KEY and is_repeated(key):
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
