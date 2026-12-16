"""Rilevamento del tipo di input: estensione e primi byte del contenuto."""

from dataclasses import dataclass
from pathlib import Path

from mdma.core.assets import AssetStore
from mdma.core.errors import MissingFileError, NotAFileError, UnreadableFileError
from mdma.core.options import Options

HEAD_SIZE = 4096


@dataclass(frozen=True)
class Source:
    path: Path | None
    extension: str
    head: bytes
    options: Options = Options()
    url: str | None = None
    """Per i link: in questo caso non c'è un file."""
    assets: AssetStore | None = None
    """Dove i convertitori mettono le immagini estratte. `None`: non si estraggono."""


def inspect_source(path: Path, options: Options | None = None) -> Source:
    if not path.exists():
        raise MissingFileError(f"Il file «{path}» non esiste.")
    if path.is_dir():
        raise NotAFileError(f"«{path}» è una cartella: indica un file.")
    try:
        with open(path, "rb") as stream:
            head = stream.read(HEAD_SIZE)
    except OSError as error:
        raise UnreadableFileError(
            f"Non riesco a leggere «{path.name}»: controlla i permessi e che non sia in uso."
        ) from error
    return Source(path=path, extension=path.suffix.lower(), head=head, options=options or Options())
