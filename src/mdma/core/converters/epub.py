"""ePub: un archivio ZIP di pagine web, con un ordine di lettura e un indice.

Si legge un capitolo alla volta. I titoli di primo livello del Markdown seguono l'indice
del libro, così si può poi dividere in un file per capitolo.
"""

import posixpath
import zipfile
from collections.abc import Iterator
from dataclasses import dataclass
from urllib.parse import unquote
from xml.etree import ElementTree

from bs4 import BeautifulSoup

from mdma.core.assets import PLACEHOLDER
from mdma.core.converters.html import to_markdown
from mdma.core.converters.office import empty
from mdma.core.detect import Source
from mdma.core.document import Document
from mdma.core.errors import CorruptFileError
from mdma.core.language import detect_language
from mdma.core.options import LANGUAGES

NS = {
    "c": "urn:oasis:names:tc:opendocument:xmlns:container",
    "opf": "http://www.idpf.org/2007/opf",
    "dc": "http://purl.org/dc/elements/1.1/",
    "ncx": "http://www.daisy.org/z3986/2005/ncx/",
    "enc": "http://www.w3.org/2001/04/xmlenc#",
}
# Cifratura dei soli caratteri tipografici: il testo resta leggibile.
FONT_OBFUSCATION = (
    "http://www.idpf.org/2008/embedding",
    "http://ns.adobe.com/pdf/enc#RC",
)
HEADINGS = ("h1", "h2", "h3", "h4", "h5", "h6")


@dataclass
class Entry:
    """Una voce dell'indice."""

    label: str
    path: str
    anchor: str
    depth: int


@dataclass
class Book:
    title: str
    language: str | None
    spine: list[str]
    toc: list[Entry]


class EpubConverter:
    extensions = (".epub",)

    def accepts(self, source: Source) -> bool:
        return source.extension in self.extensions

    def convert(self, source: Source) -> Document:
        try:
            with zipfile.ZipFile(source.path) as archive:
                _check_drm(source, archive)
                book = _read_book(archive)
        except CorruptFileError:
            raise
        except Exception as error:
            raise _damaged(source) from error

        document = Document(
            title=book.title or source.path.stem,
            source=source.path.name,
            blocks=[],
            total=len(book.spine),
        )
        chosen = source.options.languages
        document.language = chosen[0] if len(chosen) == 1 else book.language
        document.blocks = _blocks(source, book, document)
        return document


def _damaged(source: Source) -> CorruptFileError:
    return CorruptFileError(f"Non riesco ad aprire «{source.path.name}»: il file è danneggiato.")


def _xml(archive: zipfile.ZipFile, name: str) -> ElementTree.Element:
    return ElementTree.fromstring(archive.read(name))


def _check_drm(source: Source, archive: zipfile.ZipFile) -> None:
    if "META-INF/encryption.xml" not in archive.namelist():
        return
    methods = _xml(archive, "META-INF/encryption.xml").iter(f"{{{NS['enc']}}}EncryptionMethod")
    if any(method.get("Algorithm") not in FONT_OBFUSCATION for method in methods):
        raise CorruptFileError(f"«{source.path.name}» è protetto da DRM: non si può convertire.")


def _join(base: str, href: str) -> tuple[str, str]:
    path, _, anchor = href.partition("#")
    full = posixpath.normpath(posixpath.join(posixpath.dirname(base), unquote(path)))
    return full, anchor


def _read_book(archive: zipfile.ZipFile) -> Book:
    opf_path = _xml(archive, "META-INF/container.xml").find(".//c:rootfile", NS).get("full-path")
    package = _xml(archive, opf_path)
    manifest = {item.get("id"): item for item in package.iterfind("opf:manifest/opf:item", NS)}
    spine_node = package.find("opf:spine", NS)

    nav = next((i for i in manifest.values() if "nav" in i.get("properties", "").split()), None)
    ncx = manifest.get(spine_node.get("toc"))
    toc: list[Entry] = []
    if nav is not None:
        toc = _nav_entries(archive, _join(opf_path, nav.get("href"))[0])
    if not toc and ncx is not None:
        toc = _ncx_entries(archive, _join(opf_path, ncx.get("href"))[0])

    spine = [
        _join(opf_path, manifest[ref.get("idref")].get("href"))[0]
        for ref in spine_node.iterfind("opf:itemref", NS)
        if ref.get("idref") in manifest and manifest[ref.get("idref")] is not nav
    ]
    language = (package.findtext(".//dc:language", "", NS) or "")[:2].lower()
    return Book(
        title=" ".join((package.findtext(".//dc:title", "", NS) or "").split()),
        language=language if language in LANGUAGES else None,
        spine=spine,
        toc=toc,
    )


def _nav_entries(archive: zipfile.ZipFile, path: str) -> list[Entry]:
    soup = BeautifulSoup(archive.read(path), "html.parser")
    nav = soup.find("nav", attrs={"epub:type": "toc"}) or soup.find("nav")
    entries = []
    for link in nav.find_all("a", href=True) if nav else []:
        target, anchor = _join(path, link["href"])
        label = " ".join(link.get_text().split())
        depth = len(link.find_parents("ol")) - 1
        entries.append(Entry(label, target, anchor, max(0, depth)))
    return entries


def _ncx_entries(archive: zipfile.ZipFile, path: str) -> list[Entry]:
    entries = []

    def walk(node: ElementTree.Element, depth: int) -> None:
        for point in node.findall("ncx:navPoint", NS):
            label = " ".join((point.findtext("ncx:navLabel/ncx:text", "", NS)).split())
            target, anchor = _join(path, point.find("ncx:content", NS).get("src"))
            entries.append(Entry(label, target, anchor, depth))
            walk(point, depth + 1)

    walk(_xml(archive, path).find("ncx:navMap", NS), 0)
    return entries


def _same_title(first: str, second: str) -> bool:
    return " ".join(first.split()).casefold() == " ".join(second.split()).casefold()


def _apply_chapters(soup: BeautifulSoup, body, entries: list[Entry]) -> None:
    """Rende `h1` solo i punti in cui l'indice fa cominciare un capitolo."""
    chapters = []
    for entry in entries:
        target = soup.find(id=entry.anchor) if entry.anchor else None
        if target is None:
            target = body.find(True) or body
        # L'ancora può stare dentro il titolo: allora vale il titolo che la contiene.
        target = target.find_parent(HEADINGS) or target
        heading = target if target.name in HEADINGS else target.find(HEADINGS)
        if heading is None or not _same_title(heading.get_text(), entry.label):
            heading = soup.new_tag("h1")
            heading.string = entry.label
            if target is body:
                body.insert(0, heading)
            else:
                target.insert_before(heading)
        heading.name = "h1"
        chapters.append(heading)
    for other in body.find_all("h1"):
        if not any(other is chapter for chapter in chapters):
            other.name = "h2"


def _extract_images(body, archive: zipfile.ZipFile, path: str, store) -> None:
    """Salva le immagini del capitolo e le rimanda al segnaposto dei collegamenti."""
    for image in body.find_all("img"):
        source = image.get("src", "")
        name = None
        if store is not None and source and not source.startswith(("data:", "http:", "https:")):
            try:
                name = store.add(archive.read(_join(path, source)[0]))
            except KeyError:  # il libro rimanda a un file che non contiene
                name = None
        image["src"] = store.link(name) if name else ""


def _chapter(data: bytes, entries: list[Entry], has_toc: bool, archive=None, path="", store=None):
    soup = BeautifulSoup(data, "html.parser")
    body = soup.body or soup
    for unwanted in body.find_all(["script", "style", "nav"]):
        unwanted.decompose()
    _extract_images(body, archive, path, store)
    has_content = (
        body.get_text(strip=True)
        or body.find("img", alt=True)
        or body.find("img", src=lambda value: value and value.startswith(PLACEHOLDER))
    )
    if has_toc and has_content:
        _apply_chapters(soup, body, entries)
    return to_markdown(body.decode_contents(), store) if has_content else ""


def _blocks(source: Source, book: Book, document: Document) -> Iterator[str]:
    top = [entry for entry in book.toc if entry.depth == 0 and entry.label]
    # Con un file per capitolo l'indice lo scrive la divisione, con i collegamenti ai file.
    if book.toc and not source.options.split:
        lines = (f"{'  ' * entry.depth}- {entry.label}\n" for entry in book.toc if entry.label)
        yield "## Indice\n\n" + "".join(lines) + "\n"

    samples: list[str] = []
    written = False
    try:
        with zipfile.ZipFile(source.path) as archive:
            for number, path in enumerate(book.spine, start=1):
                entries = [entry for entry in top if entry.path == path]
                data = archive.read(path)
                text = _chapter(data, entries, bool(top), archive, path, source.assets)
                document.done = number
                if text and len(samples) < 20:
                    samples.append(text[:4000])
                written = written or bool(text)
                yield f"{text}\n\n" if text else ""
    except Exception as error:
        raise _damaged(source) from error
    if not written:
        raise empty(source)
    document.language = document.language or detect_language(samples)
