"""Le immagini estratte dai documenti.

I convertitori le raccolgono in una cartella temporanea e scrivono nel testo un collegamento
con un segnaposto. A conversione finita `publish` le sposta accanto al .md e sistema i link.
"""

import hashlib
import io
import os
import secrets
import shutil
from pathlib import Path
from urllib.parse import quote

from PIL import Image

MIN_SIDE = 40
"""Sotto questa misura (in pixel) è quasi sempre un'icona o una linea decorativa."""
EXTENSIONS = {"PNG": "png", "JPEG": "jpg", "GIF": "gif", "WEBP": "webp"}


class AssetStore:
    def __init__(self, folder: Path, text=None) -> None:
        self.folder = folder
        self.text = text
        # Casuale a ogni conversione: nessun testo del documento può coincidere per caso.
        self.marker = f"mdma-img-{secrets.token_hex(8)}:"
        """Chi legge il testo dentro le immagini (`ImageText`), o `None`."""
        self.count = 0
        self._seen: set[str] = set()

    def add(self, data: bytes) -> str | None:
        """Salva l'immagine e ne dà il nome. `None`: non serve (piccola, ripetuta, illeggibile)."""
        digest = hashlib.sha1(data).hexdigest()
        if digest in self._seen:
            return None
        try:
            with Image.open(io.BytesIO(data)) as image:
                width, height = image.size
                extension = EXTENSIONS.get(image.format or "")
        except Exception:  # Pillow lancia tipi diversi di eccezione sui file rovinati.
            return None
        if extension is None or min(width, height) < MIN_SIDE:
            return None
        self._seen.add(digest)
        self.count += 1
        name = f"img-{self.count:03d}.{extension}"
        (self.folder / name).write_bytes(data)
        return name

    def link(self, name: str) -> str:
        return self.marker + name

    def text_block(self, name: str) -> str:
        """Il testo scritto nell'immagine, già in Markdown («» se non c'è o non si legge)."""
        if self.text is None:
            return ""
        with Image.open(self.folder / name) as image:
            return self.text.block(image)

    @property
    def warnings(self) -> list[str]:
        return self.text.warnings if self.text else []


def images_folder(target: Path) -> Path:
    """Dove vanno le immagini di un risultato: una cartella accanto al file .md."""
    return target.with_name(f"{target.stem}_immagini")


def _free_folder(wanted: Path) -> Path:
    """`wanted`, o la prima variante libera (`nome_immagini-2`, `-3`...)."""
    number = 2
    folder = wanted
    while folder.exists():
        folder = wanted.with_name(f"{wanted.name}-{number}")
        number += 1
    return folder


def publish(store: AssetStore, target: Path, overwrite: bool, warnings: list[str]) -> None:
    """Sposta le immagini accanto al risultato e scrive i collegamenti definitivi.

    `target` è il .md, oppure la cartella dei capitoli (le immagini vanno al suo interno).
    Una cartella già esistente non si tocca, salvo con `overwrite`: si usa un altro nome.
    """
    if not store.count:
        return
    if target.is_dir():
        folder, prefix, files = target / "immagini", "immagini/", sorted(target.glob("*.md"))
    else:
        folder = images_folder(target)
        if folder.exists() and not overwrite:
            wanted = folder
            folder = _free_folder(wanted)
            warnings.append(
                f"La cartella «{wanted.name}» esiste già e non l'ho toccata: "
                f"ho salvato le immagini in «{folder.name}»."
            )
        prefix, files = quote(folder.name) + "/", [target]
    for path in files:
        _replace_links(path, store.marker, prefix)
    if folder.exists() and overwrite:
        shutil.rmtree(folder)
    shutil.move(store.folder, folder)


def _replace_links(path: Path, marker: str, prefix: str) -> None:
    temporary = path.with_name(path.name + ".tmp")
    try:
        with (
            open(path, encoding="utf-8") as source,
            open(temporary, "w", encoding="utf-8", newline="\n") as output,
        ):
            output.writelines(line.replace(marker, prefix) for line in source)
        os.replace(temporary, path)
    finally:
        temporary.unlink(missing_ok=True)
