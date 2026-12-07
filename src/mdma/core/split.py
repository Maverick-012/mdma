"""Divide un .md già scritto in un file per capitolo, con un indice. Legge riga per riga."""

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


def split_chapters(source: Path, folder: Path) -> None:
    """Scrive in `folder` (vuota) l'indice e un file per ogni titolo di primo livello."""
    lines = _chapter_starts(source)
    header = [next(lines)[0]]  # «---»
    for line, _ in lines:
        header.append(line)
        if line == "---\n":
            break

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
