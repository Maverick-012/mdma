"""Rigenera gli ePub di prova: python tests/fixtures/genera_epub.py"""

import sys
import zipfile
from pathlib import Path

HERE = Path(__file__).parent
sys.path.append(str(HERE.parent))

from fixtures.genera_pdf import LIBRI  # noqa: E402

CAPITOLI = {
    "it": ["La città", "Le finestre", "I dati"],
    "en": ["The town", "The windows", "The figures"],
    "fr": ["La ville", "Les fenêtres", "Les données"],
    "de": ["Die Straße", "Die Fenster", "Die Zahlen"],
}

CONTAINER = """<?xml version="1.0"?>
<container version="1.0" xmlns="urn:oasis:names:tc:opendocument:xmlns:container">
  <rootfiles>
    <rootfile full-path="OEBPS/content.opf" media-type="application/oebps-package+xml"/>
  </rootfiles>
</container>"""


def page(title, body):
    return (
        '<?xml version="1.0" encoding="utf-8"?>\n'
        '<html xmlns="http://www.w3.org/1999/xhtml">'
        f"<head><title>{title}</title><style>p {{ color: red }}</style></head>"
        f"<body>{body}</body></html>"
    )


def nav_document(entries):
    items = "".join(f'<li><a href="{href}">{label}</a></li>' for label, href in entries)
    return page(
        "Nav",
        f'<nav xmlns:epub="http://www.idpf.org/2007/ops" epub:type="toc"><ol>{items}</ol></nav>',
    )


def ncx_document(entries):
    points = "".join(
        f'<navPoint id="n{i}" playOrder="{i}"><navLabel><text>{label}</text></navLabel>'
        f'<content src="{href}"/></navPoint>'
        for i, (label, href) in enumerate(entries, start=1)
    )
    return (
        '<?xml version="1.0" encoding="utf-8"?>'
        f'<ncx xmlns="http://www.daisy.org/z3986/2005/ncx/" version="2005-1">'
        f"<navMap>{points}</navMap></ncx>"
    )


def write_epub(path, title, language, files, entries, old_style=False, extra=None):
    """`files`: lista di (nome, contenuto XHTML) nell'ordine di lettura."""
    manifest = "".join(
        f'<item id="c{i}" href="{name}" media-type="application/xhtml+xml"/>'
        for i, (name, _) in enumerate(files)
    )
    if old_style:
        manifest += '<item id="ncx" href="toc.ncx" media-type="application/x-dtbncx+xml"/>'
        toc_name, toc = "toc.ncx", ncx_document(entries)
    else:
        manifest += (
            '<item id="nav" href="nav.xhtml" media-type="application/xhtml+xml" properties="nav"/>'
        )
        toc_name, toc = "nav.xhtml", nav_document(entries)
    spine = "".join(f'<itemref idref="c{i}"/>' for i in range(len(files)))
    opf = (
        '<?xml version="1.0" encoding="utf-8"?>'
        '<package xmlns="http://www.idpf.org/2007/opf" version="3.0" unique-identifier="id">'
        '<metadata xmlns:dc="http://purl.org/dc/elements/1.1/">'
        f'<dc:identifier id="id">prova</dc:identifier><dc:title>{title}</dc:title>'
        f"<dc:language>{language}</dc:language></metadata>"
        f"<manifest>{manifest}</manifest>"
        f"<spine{' toc=' + chr(34) + 'ncx' + chr(34) if old_style else ''}>{spine}</spine>"
        "</package>"
    )
    with zipfile.ZipFile(path, "w", zipfile.ZIP_DEFLATED) as archive:
        archive.writestr("mimetype", "application/epub+zip", compress_type=zipfile.ZIP_STORED)
        archive.writestr("META-INF/container.xml", CONTAINER)
        archive.writestr("OEBPS/content.opf", opf)
        archive.writestr(f"OEBPS/{toc_name}", toc)
        for name, content in files:
            archive.writestr(f"OEBPS/{name}", content)
        for name, content in (extra or {}).items():
            archive.writestr(name, content)


def chapters(language):
    book = LIBRI[language]
    files, entries = [], []
    for number, (label, lines) in enumerate(
        zip(CAPITOLI[language], book["pagine"], strict=True), start=1
    ):
        text = " ".join(lines)
        # Il primo capitolo ha il titolo nel testo, gli altri solo nell'indice.
        heading = f"<h2>{label}</h2>" if number == 1 else ""
        body = f"{heading}<p>{text}</p>"
        if number == 2:
            body += (
                "<ul><li><b>1</b></li><li><i>2</i></li></ul>"
                '<img src="x.png" alt="schema"/><a href="c1.xhtml">→</a>'
            )
        files.append((f"c{number}.xhtml", page(label, body)))
        entries.append((label, f"c{number}.xhtml"))
    return files, entries


if __name__ == "__main__":
    for language, book in LIBRI.items():
        files, entries = chapters(language)
        write_epub(
            HERE / f"{language}.epub",
            book["titolo"],
            language,
            files,
            entries,
            old_style=language in ("en", "de"),
        )
