"""Pagine già lette, salvate su disco per riprendere una conversione interrotta.

Ogni conversione lavora su una copia propria: due conversioni dello stesso file non si
disturbano. La cartella condivisa serve solo a riprendere dopo un'interruzione.
"""

import hashlib
import json
import os
import shutil
import sys
import tempfile
import time
from pathlib import Path

MAX_AGE_SECONDS = 7 * 24 * 3600


def cache_root() -> Path:
    if custom := os.environ.get("MDMA_CACHE_DIR"):
        return Path(custom)
    if sys.platform == "win32" and (local := os.environ.get("LOCALAPPDATA")):
        return Path(local) / "mdma" / "cache"
    return Path.home() / ".cache" / "mdma"


def _remove_old(root: Path) -> None:
    for folder in root.glob("*"):
        try:
            if time.time() - folder.stat().st_mtime > MAX_AGE_SECONDS:
                shutil.rmtree(folder, ignore_errors=True)
        except OSError:
            continue


def _write(destination: Path, text: str) -> None:
    handle, temporary = tempfile.mkstemp(dir=destination.parent, suffix=".tmp")
    try:
        with open(handle, "w", encoding="utf-8") as output:
            output.write(text)
        os.replace(temporary, destination)
    finally:
        Path(temporary).unlink(missing_ok=True)


class PageCache:
    """Pagine di un file (identificato dal contenuto) lette con certe impostazioni."""

    def __init__(self, source: Path, settings: str) -> None:
        digest = hashlib.sha256(settings.encode())
        with open(source, "rb") as stream:
            while chunk := stream.read(1024 * 1024):
                digest.update(chunk)
        root = cache_root()
        _remove_old(root)
        self.folder = root / digest.hexdigest()[:32]
        root.mkdir(parents=True, exist_ok=True)
        self.work = Path(tempfile.mkdtemp(prefix="run-", dir=root))
        for path in self.folder.glob("*.json"):
            try:
                text = path.read_text(encoding="utf-8")
                json.loads(text)
            except (OSError, ValueError):
                # Salvata a metà (per esempio disco pieno): si rilegge.
                continue
            (self.work / path.name).write_text(text, encoding="utf-8")

    def _name(self, number: int) -> str:
        return f"{number:06}.json"

    def has(self, number: int) -> bool:
        return (self.work / self._name(number)).is_file()

    def load(self, number: int) -> dict:
        return json.loads((self.work / self._name(number)).read_text(encoding="utf-8"))

    def save(self, number: int, page: dict) -> None:
        text = json.dumps(page, ensure_ascii=False)
        _write(self.work / self._name(number), text)
        try:
            self.folder.mkdir(parents=True, exist_ok=True)
            _write(self.folder / self._name(number), text)
        except OSError:
            # Un'altra conversione dello stesso file sta scrivendo la stessa pagina.
            pass

    def clear(self) -> None:
        """A lavoro riuscito: non serve più riprendere."""
        shutil.rmtree(self.folder, ignore_errors=True)

    def close(self) -> None:
        shutil.rmtree(self.work, ignore_errors=True)
