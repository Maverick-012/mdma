"""File di testo semplice (.txt) in UTF-8."""

from collections.abc import Iterator
from pathlib import Path

from mdma.core.detect import Source
from mdma.core.document import Document
from mdma.core.errors import CorruptFileError, EmptyFileError

CHUNK_SIZE = 64 * 1024


class TextConverter:
    extensions = (".txt",)

    def accepts(self, source: Source) -> bool:
        return source.extension in self.extensions

    def convert(self, source: Source) -> Document:
        path = source.path
        return Document(title=path.stem, source=path.name, blocks=_read_blocks(path))


def _read_blocks(path: Path) -> Iterator[str]:
    invalid = (
        f"«{path.name}» non è un file di testo valido: è danneggiato o non è in UTF-8. "
        "Aprilo con un editor e salvalo di nuovo scegliendo la codifica UTF-8."
    )
    has_content = False
    try:
        # utf-8-sig toglie il BOM che il Blocco note di Windows può aggiungere.
        with open(path, encoding="utf-8-sig") as stream:
            while chunk := stream.read(CHUNK_SIZE):
                if "\0" in chunk:
                    raise CorruptFileError(invalid)
                has_content = has_content or not chunk.isspace()
                yield chunk
    except UnicodeDecodeError as error:
        raise CorruptFileError(invalid) from error
    if not has_content:
        raise EmptyFileError(f"«{path.name}» è vuoto: non c'è niente da convertire.")
