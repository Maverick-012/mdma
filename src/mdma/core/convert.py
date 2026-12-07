"""Il flusso completo di conversione, usato sia dalla CLI sia dal web."""

from collections.abc import Callable
from pathlib import Path

from mdma.core.detect import inspect_source
from mdma.core.errors import DestinationExistsError, OutputError
from mdma.core.options import Options
from mdma.core.registry import Registry, default_registry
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
    """Converte un file e restituisce il percorso del .md creato."""
    source = inspect_source(path, options)
    converter = (registry or default_registry()).find(source)

    folder = output_dir or path.parent
    destination = folder / f"{path.stem}.md"
    if destination.exists() and not overwrite:
        raise DestinationExistsError(f"«{destination}» esiste già: non lo sovrascrivo.")

    try:
        folder.mkdir(parents=True, exist_ok=True)
        document = converter.convert(source)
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
