"""Tesseract, chiamato come programma esterno: l'immagine passa in memoria, senza file."""

import io
import os
import subprocess
import sys
from pathlib import Path
from statistics import median

from PIL import Image

from mdma.core.errors import OcrError

CODES = {"it": "ita", "en": "eng", "fr": "fra", "de": "deu"}
# Sotto questa sicurezza media una riga è quasi sempre un pezzo di figura letto come testo.
MIN_CONFIDENCE = 45


def find_executable() -> str | None:
    # Non si usa shutil.which: su Windows guarda prima nella cartella corrente, dove un
    # archivio di documenti potrebbe contenere un falso «tesseract.exe».
    name = "tesseract.exe" if sys.platform == "win32" else "tesseract"
    for entry in os.environ.get("PATH", "").split(os.pathsep):
        folder = entry.strip('"')
        candidate = Path(folder) / name
        if os.path.isabs(folder) and candidate.is_file() and os.access(candidate, os.X_OK):
            return str(candidate)
    # L'installatore per Windows non sempre aggiunge Tesseract al PATH.
    for variable, folder in (
        ("ProgramFiles", "Tesseract-OCR"),
        ("ProgramFiles(x86)", "Tesseract-OCR"),
        ("LOCALAPPDATA", "Programs/Tesseract-OCR"),
    ):
        base = os.environ.get(variable)
        if base and (candidate := Path(base) / folder / "tesseract.exe").is_file():
            return str(candidate)
    return None


def _run(arguments: list[str], data: bytes | None = None) -> str:
    # Si leggono più pagine insieme: un solo thread per ciascuna evita che si ostacolino.
    environment = {**os.environ, "OMP_THREAD_LIMIT": "1"}
    flags = subprocess.CREATE_NO_WINDOW if sys.platform == "win32" else 0
    try:
        result = subprocess.run(
            arguments, input=data, capture_output=True, env=environment, creationflags=flags
        )
    except OSError as error:
        raise OcrError(
            "Non riesco ad avviare Tesseract: forse è bloccato dall'antivirus o dalle regole "
            f"del computer. Dettaglio: {error}"
        ) from error
    if result.returncode:
        detail = result.stderr.decode("utf-8", "replace").strip()[-300:]
        raise OcrError(f"Tesseract non è riuscito a leggere una pagina. Dettaglio: {detail}")
    return result.stdout.decode("utf-8", "replace")


class TesseractEngine:
    name = "Tesseract"

    def is_available(self) -> bool:
        return find_executable() is not None

    def languages(self) -> set[str]:
        executable = find_executable()
        if executable is None:
            return set()
        installed = set(_run([executable, "--list-langs"]).split())
        return {code for code, pack in CODES.items() if pack in installed}

    def install_help(self) -> str:
        if sys.platform == "win32":
            how = (
                "winget install -i UB-Mannheim.TesseractOCR --source winget (durante "
                "l'installazione spunta le lingue italiano, francese e tedesco)"
            )
        elif sys.platform == "darwin":
            how = "brew install tesseract tesseract-lang"
        else:
            packs = " ".join(f"tesseract-ocr-{code}" for code in ("ita", "fra", "deu"))
            how = f"sudo apt install tesseract-ocr {packs}"
        return f"Per installarlo: {how}"

    def recognize(self, image: Image.Image, languages: tuple[str, ...]) -> list[dict]:
        buffer = io.BytesIO()
        image.save(buffer, "PNG", compress_level=1)
        packs = "+".join(CODES[code] for code in languages)
        output = _run(
            [find_executable(), "stdin", "stdout", "-l", packs, "--dpi", "200", "tsv"],
            buffer.getvalue(),
        )
        return _lines(output)


def _lines(tsv: str) -> list[dict]:
    """Raggruppa in righe le parole del formato TSV di Tesseract."""
    rows: dict[tuple, list[tuple[str, float, int]]] = {}
    for row in tsv.splitlines()[1:]:
        fields = row.split("\t")
        if len(fields) < 12 or fields[0] != "5" or not fields[11].strip():
            continue
        block, paragraph, number = (int(value) for value in fields[2:5])
        word = (fields[11], float(fields[10]), int(fields[9]))
        rows.setdefault((block, paragraph, number), []).append(word)

    lines = []
    paragraphs: dict[tuple, int] = {}
    for (block, paragraph, _), words in rows.items():
        text = " ".join(word for word, _, _ in words)
        confidence = sum(value for _, value, _ in words) / len(words)
        if confidence < MIN_CONFIDENCE or not any(character.isalnum() for character in text):
            continue
        key = paragraphs.setdefault((block, paragraph), len(paragraphs))
        height = median(height for _, _, height in words)
        lines.append({"k": "line", "t": text, "s": 0, "p": key, "h": height})
    return lines
