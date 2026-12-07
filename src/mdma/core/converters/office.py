"""Controlli comuni ai file Office (.docx, .pptx, .xlsx), che sono archivi ZIP."""

from collections.abc import Iterator
from contextlib import contextmanager

from mdma.core.detect import Source
from mdma.core.errors import CorruptFileError, EmptyFileError, MdmaError

# Inizio dei file Office vecchi (.doc, .xls, .ppt) e di quelli protetti da password.
OLE_SIGNATURE = bytes.fromhex("d0cf11e0a1b11ae1")


@contextmanager
def reading(source: Source) -> Iterator[None]:
    """Traduce gli errori delle librerie Office in messaggi per l'utente."""
    name = source.path.name
    if source.head.startswith(OLE_SIGNATURE):
        raise CorruptFileError(
            f"«{name}» è protetto da password o è in un vecchio formato Office. "
            "Aprilo, togli la password e salvalo di nuovo nel formato attuale."
        )
    try:
        yield
    except (MdmaError, MemoryError):
        raise
    except Exception as error:
        # Le librerie lanciano molti tipi diversi di eccezione sui file rovinati.
        raise CorruptFileError(f"Non riesco ad aprire «{name}»: il file è danneggiato.") from error


def empty(source: Source) -> EmptyFileError:
    return EmptyFileError(f"«{source.path.name}» è vuoto: non c'è niente da convertire.")
