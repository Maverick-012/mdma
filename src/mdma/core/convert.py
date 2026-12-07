"""Il flusso completo di conversione, usato sia dalla CLI sia dal web."""

import os
import shutil
import tempfile
from collections.abc import Callable
from pathlib import Path

from mdma.core.detect import inspect_source
from mdma.core.errors import DestinationExistsError, OutputError
from mdma.core.options import Options
from mdma.core.registry import Registry, default_registry
from mdma.core.split import count_chapters, replace_folder, split_chapters
from mdma.core.writer import write_markdown


def convert_file(
    path: Path,
    output_dir: Path | None = None,
    overwrite: bool = False,
    registry: Registry | None = None,
    on_warning: Callable[[str], None] | None = None,
    on_progress: Callable[[int, int], None] | None = None,
    options: Options | None = None,
) -> Path:
    """Converte un file. Restituisce il .md creato, o la cartella se diviso in capitoli."""
    source = inspect_source(path, options)
    converter = (registry or default_registry()).find(source)

    folder = output_dir or path.parent
    split = source.options.split
    destination = folder / (path.stem if split else f"{path.stem}.md")
    _check_free(destination, overwrite)

    try:
        folder.mkdir(parents=True, exist_ok=True)
        document = converter.convert(source)
        if split:
            destination = _write_split(document, destination, overwrite, on_progress)
        else:
            write_markdown(document, destination, on_progress=on_progress)
    except OSError as error:
        raise OutputError(
            f"Non riesco a scrivere «{destination}»: controlla la cartella e i permessi. "
            f"Dettaglio tecnico: {type(error).__name__}: {error}"
        ) from error
    if on_warning:
        for warning in document.warnings:
            on_warning(warning)
    return destination


def _check_free(destination: Path, overwrite: bool) -> None:
    if destination.exists() and not overwrite:
        raise DestinationExistsError(f"«{destination}» esiste già: non lo sovrascrivo.")


def _write_split(document, destination: Path, overwrite: bool, on_progress) -> Path:
    work = Path(tempfile.mkdtemp(dir=destination.parent, suffix=".tmp"))
    try:
        whole = work / "intero.md"
        write_markdown(document, whole, on_progress=on_progress)
        if count_chapters(whole) < 2:
            single = destination.with_name(f"{destination.name}.md")
            _check_free(single, overwrite)
            os.replace(whole, single)
            document.warnings.append(
                "Non ho trovato almeno due capitoli (titoli principali): ho creato un file unico."
            )
            return single
        chapters = work / "capitoli"
        chapters.mkdir()
        split_chapters(whole, chapters)
        replace_folder(chapters, destination)
        return destination
    finally:
        shutil.rmtree(work, ignore_errors=True)
