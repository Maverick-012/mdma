"""Il flusso completo di conversione, usato sia dalla CLI sia dal web."""

import dataclasses
import os
import shutil
import tempfile
from collections.abc import Callable
from pathlib import Path

from mdma.core.assets import AssetStore, images_folder, publish
from mdma.core.converters.youtube import link_problem, looks_like_link, video_url
from mdma.core.detect import Source, inspect_source
from mdma.core.errors import DestinationExistsError, OutputError, UnsupportedFormatError
from mdma.core.image_text import ImageText
from mdma.core.options import Options
from mdma.core.registry import Registry, default_registry
from mdma.core.split import (
    count_chapters,
    estimate_file_tokens,
    replace_folder,
    split_chapters,
    split_tokens,
)
from mdma.core.writer import write_markdown


def convert_file(
    path: Path | str,
    output_dir: Path | None = None,
    overwrite: bool = False,
    registry: Registry | None = None,
    on_warning: Callable[[str], None] | None = None,
    on_progress: Callable[[int, int], None] | None = None,
    options: Options | None = None,
) -> Path:
    """Converte un file o un link YouTube.

    Restituisce il .md creato, o la cartella se diviso in capitoli.
    """
    source = _source(path, options or Options())
    converter = (registry or default_registry()).find(source)

    # Per un link il nome si conosce solo dopo aver letto il titolo.
    folder = output_dir or (source.path.parent if source.path else Path.cwd())
    split = source.options.split or bool(source.options.max_tokens)

    def target(stem: str) -> Path:
        return folder / (stem if split else f"{stem}.md")

    destination = target(source.path.stem) if source.path else folder
    if source.path:
        _check_free(destination, overwrite)
        if split:
            # Se non ci sarà niente da dividere si scriverà il file unico: va controllato ora.
            _check_free(folder / f"{source.path.stem}.md", overwrite)
        if source.options.images:
            _check_free(images_folder(folder / f"{source.path.stem}.md"), overwrite)

    store = None
    try:
        folder.mkdir(parents=True, exist_ok=True)
        if source.options.images:
            # Nella cartella di output, non in quella temporanea del sistema: se il lavoro
            # viene fermato di forza (come l'annullamento dal web) sparisce con la sua cartella.
            store = AssetStore(
                Path(tempfile.mkdtemp(dir=folder, prefix="mdma-immagini-", suffix=".tmp")),
                ImageText(source.options),
            )
            source = dataclasses.replace(source, assets=store)
        document = converter.convert(source)
        options = source.options
        if options.pages and not getattr(converter, "reads_pages", False):
            document.warnings.append("L'opzione sulle pagine vale solo per i PDF: l'ho ignorata.")
        if len(source.options.languages) == 1:
            document.language = source.options.languages[0]
        if not source.path:
            destination = target(document.filename or "documento")
            _check_free(destination, overwrite)
        if split:
            destination = _write_split(
                document, destination, overwrite, on_progress, source.options, store
            )
        else:
            write_markdown(document, destination, on_progress=on_progress, overwrite=overwrite)
            if store:
                publish(store, destination, overwrite)
    except OSError as error:
        raise OutputError(
            f"Non riesco a scrivere «{destination}»: controlla la cartella e i permessi. "
            f"Dettaglio tecnico: {type(error).__name__}: {error}"
        ) from error
    finally:
        if store:
            shutil.rmtree(store.folder, ignore_errors=True)
    if store:
        document.warnings.extend(store.warnings)
    for action in document.on_saved:
        action()
    if on_warning:
        for warning in document.warnings:
            on_warning(warning)
    return destination


def _source(path: Path | str, options: Options) -> Source:
    if isinstance(path, str):
        if url := video_url(path):
            return Source(path=None, extension="", head=b"", options=options, url=url)
        if looks_like_link(path) and not Path(path).exists():
            raise UnsupportedFormatError(link_problem(path))
    return inspect_source(Path(path), options)


def _check_free(destination: Path, overwrite: bool) -> None:
    if destination.exists() and not overwrite:
        raise DestinationExistsError(f"«{destination}» esiste già: non lo sovrascrivo.")


def _write_split(
    document, destination: Path, overwrite: bool, on_progress, options, store=None
) -> Path:
    """Divide in capitoli, in blocchi di token, o in entrambi. Se non serve, un file solo."""
    work = Path(tempfile.mkdtemp(dir=destination.parent, suffix=".tmp"))
    try:
        whole = work / "intero.md"
        write_markdown(document, whole, on_progress=on_progress)
        chapters = options.split and count_chapters(whole) >= 2
        if options.split and not chapters:
            document.warnings.append(
                "Non ho trovato almeno due capitoli (titoli principali): non divido per capitoli."
            )
        limit = options.max_tokens
        too_big = limit and estimate_file_tokens(whole) > limit
        if not chapters and not too_big:
            single = destination.with_name(f"{destination.name}.md")
            _check_free(single, overwrite)
            os.replace(whole, single)
            if store:
                publish(store, single, overwrite)
            return single
        _check_free(destination, overwrite)
        parts = work / "parti"
        parts.mkdir()
        if too_big:
            split_tokens(whole, parts, chapters, limit)
        else:
            split_chapters(whole, parts)
        if store:
            publish(store, parts, overwrite)
        replace_folder(parts, destination)
        return destination
    finally:
        shutil.rmtree(work, ignore_errors=True)
