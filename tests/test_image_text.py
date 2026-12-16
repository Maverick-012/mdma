"""Il testo scritto dentro le immagini dei documenti, letto con l'OCR."""

import zipfile

import docx
import pptx
import pytest
from fixtures.genera_epub import page, write_epub
from fixtures.genera_pdf import LIBRI, book_page
from PIL import Image
from pptx.util import Inches
from test_images import convert, make_pdf_with_image
from test_office import LANGUAGES
from test_pdf import assert_has, flat, needs_tesseract

from mdma.core.options import Options

LABEL = "> Testo nell'immagine:"


def docx_with_image(path, image):
    image.save(path.with_suffix(".png"))
    document = docx.Document()
    document.add_paragraph("prima")
    document.add_picture(str(path.with_suffix(".png")), width=docx.shared.Inches(6))
    document.save(path)


@needs_tesseract
@pytest.mark.parametrize("language", LANGUAGES)
def test_testo_dentro_un_immagine_di_word(tmp_path, language):
    book = LIBRI[language]
    source = tmp_path / "doc.docx"
    docx_with_image(source, book_page(book, 1))

    _, body = convert(source, tmp_path)

    assert "![Immagine](doc_immagini/img-001.png)\n\n" + LABEL in body
    for line in book["pagine"][0]:
        assert_has(body, line)
    assert flat(book["titolo"]) in flat(body)


@needs_tesseract
def test_immagine_senza_testo_non_ha_il_blocco(tmp_path):
    source = tmp_path / "doc.docx"
    docx_with_image(source, Image.new("RGB", (600, 400), "blue"))

    _, body = convert(source, tmp_path)

    assert body == "prima\n\n![Immagine](doc_immagini/img-001.png)\n"


@needs_tesseract
def test_ocr_disattivato_non_legge_le_immagini(tmp_path):
    source = tmp_path / "doc.docx"
    docx_with_image(source, book_page(LIBRI["it"], 1))
    warnings = []

    _, body = convert(source, tmp_path, options=Options(ocr="off"), on_warning=warnings.append)

    assert LABEL not in body
    assert warnings == []


def test_senza_tesseract_l_immagine_resta_e_c_e_un_avviso(tmp_path, monkeypatch):
    monkeypatch.setattr("mdma.core.ocr.tesseract.find_executable", lambda: None)
    source = tmp_path / "doc.docx"
    docx_with_image(source, book_page(LIBRI["it"], 1))
    warnings = []

    out, body = convert(source, tmp_path, on_warning=warnings.append)

    assert "![Immagine](doc_immagini/img-001.png)" in body
    assert LABEL not in body
    assert len(warnings) == 1
    assert "Tesseract" in warnings[0] and "immagini" in warnings[0]
    assert (out / "doc_immagini" / "img-001.png").exists()


def test_documento_senza_immagini_non_cerca_nemmeno_tesseract(tmp_path, monkeypatch):
    monkeypatch.setattr("mdma.core.ocr.tesseract.find_executable", lambda: None)
    document = docx.Document()
    document.add_paragraph("solo testo")
    source = tmp_path / "doc.docx"
    document.save(source)
    warnings = []

    convert(source, tmp_path, on_warning=warnings.append)

    assert warnings == []


@needs_tesseract
def test_testo_dentro_un_immagine_di_powerpoint(tmp_path):
    image = tmp_path / "a.png"
    book_page(LIBRI["fr"], 1).save(image)
    presentation = pptx.Presentation()
    slide = presentation.slides.add_slide(presentation.slide_layouts[6])
    slide.shapes.add_picture(str(image), Inches(1), Inches(0.5), height=Inches(6))
    source = tmp_path / "deck.pptx"
    presentation.save(source)

    _, body = convert(source, tmp_path)

    assert LABEL in body
    assert_has(body, LIBRI["fr"]["pagine"][0][0])


@needs_tesseract
def test_testo_dentro_un_immagine_di_epub(tmp_path):
    book = LIBRI["de"]
    image = tmp_path / "a.png"
    book_page(book, 1).save(image)
    source = tmp_path / "libro.epub"
    write_epub(
        source,
        "Buch",
        "de",
        [("c.xhtml", page("c", '<h1 id="a">Eins</h1><img src="img/a.png"/>'))],
        [("Eins", "c.xhtml#a")],
        extra={"OEBPS/img/a.png": image.read_bytes()},
    )

    _, body = convert(source, tmp_path)

    assert LABEL in body
    assert_has(body, book["pagine"][0][0])


@needs_tesseract
def test_testo_dentro_un_immagine_di_pdf(tmp_path):
    source = tmp_path / "manuale.pdf"
    make_pdf_with_image(source, "it", size=(400, 566), picture=book_page(LIBRI["en"], 1))

    _, body = convert(source, tmp_path)

    assert LABEL in body
    assert_has(body, LIBRI["en"]["pagine"][0][0])


class SilentEngine:
    """Un motore OCR finto, sempre disponibile, che non legge mai niente."""

    name = "Finto"

    def is_available(self):
        return True

    def languages(self):
        return {"it", "en", "fr", "de"}

    def install_help(self):
        return ""

    def recognize(self, image, languages):
        return []


def test_immagine_rovinata_non_ferma_la_conversione(tmp_path, monkeypatch):
    monkeypatch.setattr("mdma.core.image_text.default_engine", SilentEngine)
    picture = tmp_path / "a.png"
    Image.effect_noise((200, 200), 80).save(picture)
    document = docx.Document()
    document.add_paragraph("Testo prima")
    document.add_picture(str(picture))
    document.add_paragraph("Testo dopo")
    source = tmp_path / "troncata.docx"
    document.save(source)
    with zipfile.ZipFile(source) as archive:
        items = {item.filename: archive.read(item) for item in archive.infolist()}
    items["word/media/image1.png"] = items["word/media/image1.png"][:1000]
    with zipfile.ZipFile(source, "w") as archive:
        for name, data in items.items():
            archive.writestr(name, data)
    warnings = []

    _, body = convert(source, tmp_path, on_warning=warnings.append)

    assert body == "Testo prima\n\n![Immagine](troncata_immagini/img-001.png)\n\nTesto dopo\n"
    assert len(warnings) == 1 and "immagini" in warnings[0]
