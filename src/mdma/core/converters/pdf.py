"""PDF: testo dove c'è, OCR solo sulle pagine che ne hanno bisogno.

Si lavora in due passate. La prima legge una pagina alla volta e la salva su disco (così la
memoria non cresce con il libro e un'interruzione non fa perdere il lavoro). La seconda
rimuove le testate ripetute e scrive il Markdown.
"""

import io
import math
import os
import re
from collections import Counter
from collections.abc import Iterator
from concurrent.futures import FIRST_COMPLETED, ThreadPoolExecutor, wait

import pdfplumber
import pypdfium2 as pdfium
import pypdfium2.raw as pdfium_raw

from mdma.core.cache import PageCache
from mdma.core.cleaning import find_running_lines
from mdma.core.detect import Source
from mdma.core.document import Document
from mdma.core.errors import CorruptFileError, EmptyFileError, OcrUnavailableError
from mdma.core.headings import count_numbered, mark_headings
from mdma.core.language import detect_language
from mdma.core.ocr import default_engine
from mdma.core.options import LANGUAGES, parse_pages
from mdma.core.pdf_text import page_elements
from mdma.core.reflow import fix_spacing, is_noise, join_lines, merge_broken
from mdma.core.scan import split_spread

DPI = 200
# Meno caratteri di così: la pagina è probabilmente un'immagine.
MIN_TEXT = 20
# Una pagina coperta da un'immagine, con poco testo: è una scansione con un timbro o una firma.
OVERLAY_TEXT = 200
FULL_PAGE = 0.8
# Circa un A1 a 200 dpi: oltre, si abbassa la risoluzione per non esaurire la memoria.
MAX_PIXELS = 30_000_000
SAMPLES = 5
NUMBERED_BOOK = 3
NAMES = {"it": "italiano", "en": "inglese", "fr": "francese", "de": "tedesco"}
# Cambiare quando cambia il modo di leggere le pagine: invalida quelle già salvate.
READER_VERSION = 3


class PdfConverter:
    extensions = (".pdf",)
    reads_pages = True
    """Gli altri formati non hanno pagine né OCR."""

    def accepts(self, source: Source) -> bool:
        return source.extension in self.extensions

    def convert(self, source: Source) -> Document:
        pdf = _open(source)
        pages = parse_pages(source.options.pages, len(pdf))
        document = Document(
            title=source.path.stem,
            source=source.path.name,
            blocks=[],
            pages=len(pages),
            total=len(pages),
        )
        document.blocks = _blocks(source, pdf, pages, document)
        return document


def _damaged(source: Source) -> CorruptFileError:
    return CorruptFileError(f"Non riesco ad aprire «{source.path.name}»: il file è danneggiato.")


def _open(source: Source) -> pdfium.PdfDocument:
    try:
        return pdfium.PdfDocument(source.path)
    except pdfium.PdfiumError as error:
        if "password" in str(error).lower():
            raise CorruptFileError(
                f"«{source.path.name}» è protetto da password: salvane una copia senza."
            ) from error
        raise _damaged(source) from error


def _covered_by_image(page: pdfium.PdfPage) -> bool:
    width, height = page.get_size()
    for item in page.get_objects(filter=[pdfium_raw.FPDF_PAGEOBJ_IMAGE]):
        left, bottom, right, top = item.get_bounds()
        if (right - left) * (top - bottom) >= FULL_PAGE * width * height:
            return True
    return False


def _needs_ocr(page: pdfium.PdfPage) -> bool:
    text = page.get_textpage().get_text_bounded()
    count = len("".join(text.split()))
    if count >= MIN_TEXT:
        return count < OVERLAY_TEXT and _covered_by_image(page)
    kinds = {item.type for item in page.get_objects()}
    # Immagine con poco testo, oppure testo disegnato come linee. Una pagina bianca no.
    return pdfium_raw.FPDF_PAGEOBJ_IMAGE in kinds or (
        not count and pdfium_raw.FPDF_PAGEOBJ_PATH in kinds
    )


def _has_text(pdf: pdfium.PdfDocument, number: int) -> bool:
    page = pdf[number]
    found = bool(page.get_textpage().get_text_bounded().strip())
    page.close()
    return found


def _render(pdf: pdfium.PdfDocument, number: int):
    page = pdf[number]
    width, height = page.get_size()
    scale = min(DPI / 72, math.sqrt(MAX_PIXELS / (width * height)))
    image = page.render(scale=scale, grayscale=True).to_pil()
    page.close()
    return image


def _read_scan(engine, image, languages, fallback=()) -> list[list[dict]]:
    parts = [engine.recognize(half, languages) for half in split_spread(image)]
    # Se l'OCR non trova nulla, resta il poco testo che la pagina aveva già.
    return parts if any(parts) or not fallback else [list(fallback)]


class _Plan:
    """Cosa serve fare: quali pagine richiedono l'OCR, con che motore e in quali lingue."""

    def __init__(self, source: Source, pdf, pages: list[int], document: Document) -> None:
        mode = source.options.ocr
        self.engine = default_engine()
        scanned = []
        for number in pages:
            page = pdf[number]
            if mode == "force" or _needs_ocr(page):
                scanned.append(number)
            page.close()
        self.scanned = set(scanned)
        self.languages: tuple[str, ...] = source.options.languages
        self.detected: str | None = None
        if not scanned:
            return

        count = len(scanned)
        what = "1 pagina scansionata" if count == 1 else f"{count} pagine scansionate"
        installed: set[str] = set()
        if mode != "off" and self.engine.is_available():
            installed = self.engine.languages()
        if not installed:
            reason = (
                "l'OCR è disattivato"
                if mode == "off"
                else f"{self.engine.name} non è installato. {self.engine.install_help()}"
            )
            message = f"«{source.path.name}» ha {what} che non posso leggere: {reason}"
            if len(scanned) == len(pages):
                raise OcrUnavailableError(message)
            document.warnings.append(message)
            self.scanned = set()
            return

        wanted = self.languages or LANGUAGES
        missing = [NAMES[code] for code in wanted if code not in installed]
        usable = tuple(code for code in wanted if code in installed) or tuple(sorted(installed))
        if missing:
            document.warnings.append(
                f"Manca il pacchetto lingua per {', '.join(missing)}: leggo con le altre lingue. "
                f"{self.engine.install_help()}"
            )
        if self.languages:
            self.languages = usable
            return

        # Lettura di prova con tutte le lingue su alcune pagine sparse, poi quella giusta.
        step = max(1, count // SAMPLES)
        texts = []
        for number in scanned[step // 2 :: step][:SAMPLES]:
            halves = _read_scan(self.engine, _render(pdf, number), usable)
            texts.append(" ".join(item["t"] for half in halves for item in half))
        self.detected = detect_language(texts)
        self.languages = (self.detected,) if self.detected in usable else usable


def _blocks(source: Source, pdf, pages: list[int], document: Document) -> Iterator[str]:
    try:
        plan = _Plan(source, pdf, pages, document)
        settings = f"{READER_VERSION}|{DPI}|{source.options.ocr}|{plan.languages}"
        cache = PageCache(source.path, settings)
        try:
            yield from _read_pages(source, pdf, pages, plan, cache, document)
            yield from _write_pages(source, pdf, pages, plan, cache, document)
            # Si dimentica solo quando il .md è davvero salvato.
            document.on_saved.append(cache.clear)
        finally:
            cache.close()
    except pdfium.PdfiumError as error:
        raise _damaged(source) from error
    finally:
        pdf.close()


def _read_pages(source, pdf, pages, plan, cache, document) -> Iterator[str]:
    """Prima passata. Restituisce blocchi vuoti solo per far avanzare il contatore."""
    missing = [number for number in pages if not cache.has(number)]
    document.done = len(pages) - len(missing)
    if document.done:
        document.warnings.append(
            f"Riprendo da dove ero rimasto: {document.done} pagine erano già lette."
        )
        yield ""

    workers = source.options.workers or max(1, min(8, (os.cpu_count() or 2) // 2))
    executor = ThreadPoolExecutor(max_workers=workers)
    running = {}

    def collect(everything: bool) -> int:
        finished = 0
        while running and (everything or len(running) >= workers):
            ready, _ = wait(running, return_when=FIRST_COMPLETED)
            for future in ready:
                number = running.pop(future)
                cache.save(number, {"parts": future.result()})
                finished += 1
        return finished

    try:
        with pdfplumber.open(source.path) as plumber:
            for number in missing:
                if number in plan.scanned:
                    # Si disegna qui (pdfium non è thread-safe), l'OCR gira in parallelo.
                    # Mai più di `workers` immagini in memoria.
                    image = _render(pdf, number)
                    existing = []
                    if _has_text(pdf, number):
                        page = plumber.pages[number]
                        existing = page_elements(page)
                        page.close()
                    future = executor.submit(
                        _read_scan, plan.engine, image, plan.languages, existing
                    )
                    running[future] = number
                    finished = collect(everything=False)
                else:
                    page = plumber.pages[number]
                    cache.save(number, {"parts": [page_elements(page)]})
                    page.close()
                    finished = 1
                if finished:
                    document.done += finished
                    yield ""
            while running:
                ready, _ = wait(running, return_when=FIRST_COMPLETED)
                for future in ready:
                    cache.save(running.pop(future), {"parts": future.result()})
                    document.done += 1
                yield ""
    finally:
        executor.shutdown(wait=True, cancel_futures=True)


def _parts(cache: PageCache, pages: list[int]) -> Iterator[list[dict]]:
    for number in pages:
        yield from cache.load(number)["parts"]


def _write_pages(source, pdf, pages, plan, cache, document) -> Iterator[str]:
    clean = find_running_lines(_parts(cache, pages))
    sizes: Counter = Counter()
    heights: Counter = Counter()
    numbered = 0
    vocabulary: set[str] = set()
    samples: list[str] = []
    for part in _parts(cache, pages):
        for item in part:
            if item["s"]:
                sizes[item["s"]] += len(item["t"])
            elif item.get("h"):
                heights[item["h"]] += len(item["t"])
        numbered += count_numbered(part)
        for item in part:
            vocabulary.update(re.findall(r"[^\W\d_]+(?:-[^\W\d_]+)+", item["t"].lower()))
        if len(samples) < 40:
            samples.append(" ".join(item["t"] for item in clean(part)))
    body_size = sizes.most_common(1)[0][0] if sizes else 0
    body_height = _weighted_median(heights)

    chosen = source.options.languages
    document.language = (chosen[0] if len(chosen) == 1 else None) or detect_language(samples)

    written = False
    for number in pages:
        for part in cache.load(number)["parts"]:
            items = clean(part)
            if any("h" in item for item in items):
                # In un libro con titoli numerati, l'altezza delle lettere fa solo danni.
                items = mark_headings(items, body_height, use_size=numbered < NUMBERED_BOOK)
            text = _markdown(items, body_size, document.language, vocabulary)
            if text:
                written = True
                yield text
        for link in _images(pdf, number, source.assets):
            written = True
            yield link
    if not written:
        raise EmptyFileError(f"«{source.path.name}» è vuoto: non ho trovato testo da convertire.")


def _images(pdf, number: int, store) -> Iterator[str]:
    """Le immagini incorporate nella pagina, da scrivere dopo il suo testo."""
    if store is None:
        return
    page = pdf[number]
    try:
        width, height = page.get_size()
        for item in page.get_objects(filter=[pdfium_raw.FPDF_PAGEOBJ_IMAGE]):
            left, bottom, right, top = item.get_bounds()
            if (right - left) * (top - bottom) >= FULL_PAGE * width * height:
                continue  # è la pagina stessa (una scansione): la legge l'OCR
            try:
                buffer = io.BytesIO()
                item.get_bitmap(render=True).to_pil().save(buffer, "PNG")
            except Exception:  # immagini con codifiche che pdfium non sa leggere
                continue
            if name := store.add(buffer.getvalue()):
                yield f"![Immagine]({store.link(name)})\n\n"
    finally:
        page.close()


def _weighted_median(values: Counter) -> float:
    half, seen = sum(values.values()) / 2, 0
    for value in sorted(values):
        seen += values[value]
        if seen >= half:
            return value
    return 0


def _markdown(items: list[dict], body_size: float, language, vocabulary: set[str]) -> str:
    paragraphs: list[list[dict]] = []
    for item in items:
        if paragraphs and paragraphs[-1][0]["p"] == item["p"]:
            paragraphs[-1].append(item)
        else:
            paragraphs.append([item])

    paragraphs = merge_broken(
        paragraphs,
        # Solo il testo letto con l'OCR, e mai i titoli.
        text=lambda item: item["t"] if "h" in item and not item.get("level") else "",
    )
    blocks = []
    for lines in paragraphs:
        if lines[0]["k"] != "line":
            blocks.extend(line["t"] for line in lines)
            continue
        from_ocr = "h" in lines[0]
        level = lines[0].get("level") or _heading_level(lines, body_size)
        if from_ocr and not level and len(lines) == 1 and is_noise(lines[0]["t"]):
            continue
        text = join_lines([line["t"] for line in lines], language, vocabulary)
        text = "\n".join(fix_spacing(row, language, from_ocr) for row in text.split("\n"))
        blocks.append(f"{'#' * level} {' '.join(text.split())}" if level else text)
    return "".join(f"{block}\n\n" for block in blocks)


def _heading_level(lines: list[dict], body_size: float) -> int:
    size = lines[0]["s"]
    if not body_size or lines[0]["k"] != "line" or sum(len(line["t"]) for line in lines) > 150:
        return 0
    ratio = size / body_size
    return 1 if ratio >= 1.6 else 2 if ratio >= 1.3 else 3 if ratio >= 1.15 else 0
