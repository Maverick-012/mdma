"""Divide un .md già scritto in un file per capitolo, con un indice. Legge riga per riga."""

import math
import os
import re
import shutil
import unicodedata
from collections.abc import Iterator
from pathlib import Path

INDEX = "00-indice.md"
MAX_SLUG = 60
LINK = re.compile(r"^- \[.*\]\((\d{2,}-[^)/\\]+\.md)\)$")


def _chapter_starts(path: Path) -> Iterator[tuple[str, str | None]]:
    """Ogni riga, con il titolo del capitolo se da lì ne comincia uno."""
    in_code = False
    with open(path, encoding="utf-8") as stream:
        for line in stream:
            if line.startswith("```"):
                in_code = not in_code
            title = line[2:].strip() if not in_code and line.startswith("# ") else None
            yield line, title


def count_chapters(path: Path) -> int:
    return sum(1 for _, title in _chapter_starts(path) if title)


def _slug(title: str) -> str:
    text = title.casefold()  # casefold trasforma anche ß in ss
    text = unicodedata.normalize("NFKD", text).encode("ascii", "ignore").decode()
    return re.sub(r"[^a-z0-9]+", "-", text).strip("-")[:MAX_SLUG].rstrip("-") or "capitolo"


def _read_header(lines: Iterator[tuple[str, str | None]]) -> list[str]:
    header = [next(lines)[0]]  # «---»
    for line, _ in lines:
        header.append(line)
        if line == "---\n":
            break
    return header


def split_chapters(source: Path, folder: Path) -> None:
    """Scrive in `folder` (vuota) l'indice e un file per ogni titolo di primo livello."""
    lines = _chapter_starts(source)
    header = _read_header(lines)

    width = max(2, len(str(count_chapters(source))))
    preamble = folder / "premessa.tmp"
    output = open(preamble, "w", encoding="utf-8", newline="\n")
    links: list[str] = []
    try:
        for line, title in lines:
            if title:
                output.close()
                name = f"{len(links) + 1:0{width}}-{_slug(title)}.md"
                links.append(f"- [{title}]({name})\n")
                output = open(folder / name, "w", encoding="utf-8", newline="\n")
                output.write("".join(header) + "\n")
            output.write(line)
    finally:
        output.close()

    with open(folder / INDEX, "w", encoding="utf-8", newline="\n") as index:
        index.write("".join(header) + "\n## Indice\n\n" + "".join(links))
        before = preamble.read_text(encoding="utf-8").strip()
        if before:
            index.write(f"\n## Prima del primo capitolo\n\n{before}\n")
    preamble.unlink()


def replace_folder(new: Path, destination: Path) -> None:
    """Sposta i file nuovi in `destination`. Cancella solo i vecchi file elencati nell'indice."""
    if not destination.exists():
        os.replace(new, destination)
        return
    old_index = destination / INDEX
    if old_index.is_file():
        for line in old_index.read_text(encoding="utf-8").splitlines():
            if match := LINK.match(line):
                (destination / match.group(1)).unlink(missing_ok=True)
    for path in new.iterdir():
        os.replace(path, destination / path.name)
    shutil.rmtree(new)


# --- Blocchi per modelli AI -----------------------------------------------------------

# Stima prudente per le quattro lingue: il conteggio esatto dipende dal modello.
CHARS_PER_TOKEN = 3.5
CRUMB_SPACE = 300
MIN_BODY = 600
HEADING = re.compile(r"^(#{1,6}) (.*)")


def estimate_tokens(text: str) -> int:
    return math.ceil(len(text) / CHARS_PER_TOKEN)


def estimate_file_tokens(path: Path) -> int:
    """Come `estimate_tokens`, leggendo il file a pezzi."""
    with open(path, encoding="utf-8") as stream:
        length = sum(len(chunk) for chunk in iter(lambda: stream.read(64 * 1024), ""))
    return math.ceil(length / CHARS_PER_TOKEN)


def _blocks(lines: Iterator[str]) -> Iterator[str]:
    """Paragrafi, titoli, tabelle e blocchi di codice, uno alla volta."""
    block: list[str] = []
    in_code = False
    for line in lines:
        line = line.rstrip("\n")
        if line.startswith("```"):
            in_code = not in_code
        heading = not in_code and HEADING.match(line)
        if not in_code and (not line or heading) and block:
            yield "\n".join(block)
            block = []
        if heading:
            yield line
        elif line or in_code:
            block.append(line)
    if block:
        yield "\n".join(block)


def _group(pieces: list[str], size: int, joiner: str) -> Iterator[str]:
    group = ""
    for piece in pieces:
        if group and len(group) + len(joiner) + len(piece) > size:
            yield group
            group = ""
        group = f"{group}{joiner}{piece}" if group else piece
    if group:
        yield group


def _fit(block: str, size: int) -> Iterator[str]:
    """Spezza un blocco troppo grande: tra le righe, o tra le parole."""
    if len(block) <= size:
        yield block
        return
    lines = block.split("\n")
    if len(lines) > 2 and lines[0].startswith("|") and set(lines[1]) <= set("|-: "):
        head = f"{lines[0]}\n{lines[1]}\n"
        for rows in _group(lines[2:], size - len(head), "\n"):
            yield head + rows
        return
    pieces: list[str] = []
    for line in lines:
        if len(line) <= size:
            pieces.append(line)
            continue
        words = [w[i : i + size] for w in line.split(" ") for i in range(0, len(w) or 1, size)]
        pieces.extend(_group(words, size, " "))
    yield from _group(pieces, size, "\n")


def _deeper(stack: list, block: str) -> list:
    """I titoli sotto cui ci si trova dopo `block`."""
    if not (match := HEADING.match(block)):
        return stack
    level = len(match.group(1))
    return [item for item in stack if item[0] < level] + [(level, match.group(2))]


def _pack(blocks: Iterator[str], size: int, by_chapter: bool) -> Iterator[tuple[list, list]]:
    """Raggruppa i blocchi in parti: restituisce (titoli precedenti, blocchi)."""
    stack: list = []
    current: list[str] = []
    length = 0

    def close(keep_headings: bool):
        nonlocal current, length, stack
        carried: list[str] = []
        # Un titolo non resta mai in fondo a una parte: va con il testo che introduce.
        while keep_headings and len(current) > 1 and HEADING.match(current[-1]):
            carried.insert(0, current.pop())
        context = stack
        if first := HEADING.match(current[0]):
            context = [item for item in stack if item[0] < len(first.group(1))]
        for block in current:
            stack = _deeper(stack, block)
        part = (context, current)
        current = carried
        length = sum(len(block) + 2 for block in carried)
        return part

    for block in blocks:
        if by_chapter and block.startswith("# ") and current:
            yield close(keep_headings=False)
        for piece in _fit(block, size - 200):
            full = length + len(piece) + 2 > size
            # Meglio tagliare a un titolo, se la parte è già abbastanza piena.
            at_heading = HEADING.match(piece) and length > 0.6 * size
            if current and (full or at_heading):
                yield close(keep_headings=True)
            current.append(piece)
            length += len(piece) + 2
    if current:
        yield close(keep_headings=False)


def split_tokens(source: Path, folder: Path, by_chapter: bool, max_tokens: int) -> None:
    """Scrive in `folder` (vuota) l'indice e parti di al massimo `max_tokens` token."""
    lines = _chapter_starts(source)
    header = "".join(_read_header(lines))
    # Con un'intestazione enorme resta comunque spazio per il testo: meglio sforare che perderlo.
    size = max(int(max_tokens * CHARS_PER_TOKEN) - len(header) - CRUMB_SPACE, MIN_BODY)
    width = max(2, len(str(source.stat().st_size // size * 2 + 1)))
    links: list[str] = []
    for context, blocks in _pack(_blocks(line for line, _ in lines), size, by_chapter):
        headings = [match.group(2) for b in blocks if (match := HEADING.match(b))]
        title = headings[0] if headings else (context[-1][1] if context else "")
        name = f"{len(links) + 1:0{width}}-{_slug(title) if title else 'parte'}.md"
        crumb = ""
        if context:
            trail = " > ".join(text for _, text in context)[: CRUMB_SPACE - 30]
            crumb = f"> Continua da: {trail}\n\n"
        content = f"{header}\n{crumb}" + "\n\n".join(blocks) + "\n"
        (folder / name).write_text(content, encoding="utf-8", newline="\n")
        label = f"Parte {len(links) + 1}" + (f": {title}" if title else "")
        links.append(f"- [{label}]({name})\n")
    index = f"{header}\n## Indice\n\n" + "".join(links)
    (folder / INDEX).write_text(index, encoding="utf-8", newline="\n")
