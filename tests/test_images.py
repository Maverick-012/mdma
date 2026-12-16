import io
from pathlib import Path

import docx
import pptx
import pypdfium2 as pdfium
import pytest
from fixtures.genera import TESTI
from fixtures.genera_epub import page, write_epub
from fixtures.genera_pdf import LIBRI
from PIL import Image
from pptx.enum.shapes import PP_PLACEHOLDER
from pptx.util import Inches
from test_office import LANGUAGES

from mdma import cli
from mdma.core.convert import convert_file
from mdma.core.options import Options


def png_file(path, color="red", size=(120, 90)):
    Image.new("RGB", size, color).save(path)
    return path


def convert(source, tmp_path, **kwargs):
    out = tmp_path / "out"
    result = convert_file(source, output_dir=out, **kwargs)
    text = result.read_text(encoding="utf-8")
    return out, text.split("---\n\n", 1)[1]


@pytest.mark.parametrize("language", LANGUAGES)
def test_immagine_di_word_estratta_con_il_suo_testo_alternativo(tmp_path, language):
    t = TESTI[language]
    document = docx.Document()
    document.add_paragraph(t["sezione"])
    picture = document.add_picture(str(png_file(tmp_path / "a.png")))
    picture._inline.docPr.set("descr", t["titolo"])
    document.add_paragraph(t["note"])
    source = tmp_path / "doc.docx"
    document.save(source)

    out, body = convert(source, tmp_path)

    assert body == (
        f"{t['sezione']}\n\n![{t['titolo']}](doc_immagini/img-001.png)\n\n{t['note']}\n"
    )
    saved = Image.open(out / "doc_immagini" / "img-001.png")
    assert saved.size == (120, 90)


def test_immagine_di_word_senza_testo_alternativo(tmp_path):
    document = docx.Document()
    document.add_picture(str(png_file(tmp_path / "a.png")))
    document.add_paragraph("dopo")
    source = tmp_path / "doc.docx"
    document.save(source)

    _, body = convert(source, tmp_path)

    assert body == "![Immagine](doc_immagini/img-001.png)\n\ndopo\n"


def test_logo_ripetuto_e_icone_piccole_non_si_estraggono(tmp_path):
    document = docx.Document()
    document.add_paragraph("uno")
    for _ in range(3):
        document.add_picture(str(png_file(tmp_path / "logo.png")))
    document.add_picture(str(png_file(tmp_path / "icona.png", "blue", (16, 16))))
    source = tmp_path / "doc.docx"
    document.save(source)

    out, body = convert(source, tmp_path)

    assert body.count("![") == 1
    assert [p.name for p in (out / "doc_immagini").iterdir()] == ["img-001.png"]


def test_senza_immagini_non_nasce_nessuna_cartella(tmp_path):
    document = docx.Document()
    document.add_paragraph("solo testo")
    source = tmp_path / "doc.docx"
    document.save(source)

    out, _ = convert(source, tmp_path)

    assert [p.name for p in out.iterdir()] == ["doc.md"]


def test_immagini_disattivate_resta_il_solo_testo_alternativo(tmp_path):

    document = docx.Document()
    picture = document.add_picture(str(png_file(tmp_path / "a.png")))
    picture._inline.docPr.set("descr", "Grafico")
    source = tmp_path / "doc.docx"
    document.save(source)

    out, body = convert(source, tmp_path, options=Options(images=False))

    assert body == "[Immagine: Grafico]\n"
    assert [p.name for p in out.iterdir()] == ["doc.md"]


@pytest.mark.parametrize("language", LANGUAGES)
def test_immagine_di_powerpoint_estratta(tmp_path, language):
    t = TESTI[language]
    presentation = pptx.Presentation()
    slide = presentation.slides.add_slide(presentation.slide_layouts[5])
    slide.shapes.title.text = t["sezione"]
    picture = slide.shapes.add_picture(str(png_file(tmp_path / "a.png")), Inches(1), Inches(2))
    picture._element.nvPicPr.cNvPr.set("descr", t["titolo"])
    source = tmp_path / "deck.pptx"
    presentation.save(source)

    out, body = convert(source, tmp_path)

    assert body == f"## Slide 1: {t['sezione']}\n\n![{t['titolo']}](deck_immagini/img-001.png)\n"
    assert Image.open(out / "deck_immagini" / "img-001.png").size == (120, 90)


def png_bytes(color="red", size=(120, 90)):
    buffer = io.BytesIO()
    Image.new("RGB", size, color).save(buffer, "PNG")
    return buffer.getvalue()


@pytest.mark.parametrize("language", LANGUAGES)
def test_immagine_di_epub_estratta(tmp_path, language):
    t = TESTI[language]
    body = (
        f'<h1 id="a">{t["sezione"]}</h1><p>{t["note"]}</p>'
        f'<img src="img/a.png" alt="{t["titolo"]}"/>'
    )
    source = tmp_path / "libro.epub"
    write_epub(
        source,
        t["titolo"],
        language,
        [("c.xhtml", page("c", body))],
        [(t["sezione"], "c.xhtml#a")],
        extra={"OEBPS/img/a.png": png_bytes()},
    )

    out, body = convert(source, tmp_path)

    assert f"{t['note']}\n\n![{t['titolo']}](libro_immagini/img-001.png)\n" in body
    assert (out / "libro_immagini" / "img-001.png").read_bytes() == png_bytes()


def test_capitolo_epub_con_la_sola_copertina(tmp_path):
    source = tmp_path / "libro.epub"
    write_epub(
        source,
        "Libro",
        "it",
        [
            ("cover.xhtml", page("c", '<img src="img/c.png"/>')),
            ("c.xhtml", page("c", "<h1>Uno</h1><p>testo</p>")),
        ],
        [("Uno", "c.xhtml")],
        extra={"OEBPS/img/c.png": png_bytes("blue")},
    )

    _, body = convert(source, tmp_path)

    assert "![Immagine](libro_immagini/img-001.png)" in body


def make_pdf_with_image(path, language, size=(150, 100), color="red", picture=None):
    """La prima pagina di un PDF digitale, con un'immagine incorporata sotto il testo.

    `size` è la misura (in punti) sulla pagina; `picture` i pixel, se non è un colore unico.
    """
    pdf = pdfium.PdfDocument(Path(__file__).parent / "fixtures" / f"{language}.pdf")
    image = pdfium.PdfImage.new(pdf)
    pixels = picture.convert("RGB") if picture else Image.new("RGB", size, color)
    image.set_bitmap(pdfium.PdfBitmap.from_pil(pixels))
    image.set_matrix(pdfium.PdfMatrix().scale(*size).translate(100, 100))
    page = pdf[0]
    page.insert_obj(image)
    page.gen_content()
    pdf.save(path)


@pytest.mark.parametrize("language", LANGUAGES)
def test_immagine_di_pdf_dopo_il_testo_della_pagina(tmp_path, language):
    source = tmp_path / "manuale.pdf"
    make_pdf_with_image(source, language)

    out, body = convert(source, tmp_path)

    first_page = " ".join(LIBRI[language]["pagine"][0][:1])
    assert first_page.split()[0] in body
    link = "![Immagine](manuale_immagini/img-001.png)"
    second_page = LIBRI[language]["pagine"][1][0]
    assert body.index(link) < body.index(second_page)
    assert Image.open(out / "manuale_immagini" / "img-001.png").size == (150, 100)


def test_pdf_senza_immagini_non_crea_la_cartella(tmp_path):
    out, _ = convert(Path(__file__).parent / "fixtures" / "it.pdf", tmp_path)

    assert [p.name for p in out.iterdir()] == ["it.md"]


def test_immagine_a_pagina_intera_di_un_pdf_non_si_estrae(tmp_path):
    source = tmp_path / "pagina.pdf"
    make_pdf_with_image(source, "it", size=(595, 842))

    out, body = convert(source, tmp_path, options=Options(ocr="off"))

    assert "![" not in body
    assert [p.name for p in out.iterdir()] == ["pagina.md"]


def docx_with_picture(path):
    document = docx.Document()
    document.add_paragraph("Testo")
    document.add_picture(str(png_file(path.with_suffix(".png"))))
    document.save(path)
    return path


def test_riga_di_comando_estrae_le_immagini_per_impostazione_predefinita(tmp_path, capsys):
    source = docx_with_picture(tmp_path / "doc.docx")

    assert cli.main([str(source), "-o", str(tmp_path / "out")]) == 0

    assert (tmp_path / "out" / "doc_immagini" / "img-001.png").exists()
    assert "Fatto:" in capsys.readouterr().out


def test_riga_di_comando_senza_immagini(tmp_path):
    source = docx_with_picture(tmp_path / "doc.docx")

    assert cli.main([str(source), "-o", str(tmp_path / "out"), "--senza-immagini"]) == 0

    assert [p.name for p in (tmp_path / "out").iterdir()] == ["doc.md"]


def test_l_aiuto_della_riga_di_comando_parla_delle_immagini(capsys):
    cli.main(["--help"])

    assert "--senza-immagini" in capsys.readouterr().out


@pytest.mark.parametrize("language", LANGUAGES)
def test_immagine_in_un_segnaposto_di_powerpoint(tmp_path, language):
    t = TESTI[language]
    presentation = pptx.Presentation()
    slide = presentation.slides.add_slide(presentation.slide_layouts[8])
    slide.shapes.title.text = t["sezione"]
    placeholder = next(
        shape
        for shape in slide.placeholders
        if shape.placeholder_format.type == PP_PLACEHOLDER.PICTURE
    )
    picture = placeholder.insert_picture(str(png_file(tmp_path / "a.png")))
    picture._element.nvPicPr.cNvPr.set("descr", t["titolo"])
    source = tmp_path / "deck.pptx"
    presentation.save(source)

    out, body = convert(source, tmp_path)

    assert body == f"## Slide 1: {t['sezione']}\n\n![{t['titolo']}](deck_immagini/img-001.png)\n"
    assert Image.open(out / "deck_immagini" / "img-001.png").size == (120, 90)
