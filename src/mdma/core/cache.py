"""Pagine già lette, salvate su disco per riprendere una conversione interrotta."""

import hashlib
import json
import os
import shutil
import sys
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


class PageCache:
    """Una cartella per ogni coppia (contenuto del file, impostazioni di lettura)."""

    def __init__(self, source: Path, settings: str) -> None:
        digest = hashlib.sha256(settings.encode())
        with open(source, "rb") as stream:
            while chunk := stream.read(1024 * 1024):
                digest.update(chunk)
        root = cache_root()
        _remove_old(root)
        self.folder = root / digest.hexdigest()[:32]
        self.folder.mkdir(parents=True, exist_ok=True)

    def _path(self, number: int) -> Path:
        return self.folder / f"{number:06}.json"

    def has(self, number: int) -> bool:
        return self._path(number).is_file()

    def load(self, number: int) -> dict:
        return json.loads(self._path(number).read_text(encoding="utf-8"))

    def save(self, number: int, page: dict) -> None:
        temporary = self._path(number).with_suffix(".tmp")
        temporary.write_text(json.dumps(page, ensure_ascii=False), encoding="utf-8")
        os.replace(temporary, self._path(number))

    def clear(self) -> None:
        shutil.rmtree(self.folder, ignore_errors=True)
