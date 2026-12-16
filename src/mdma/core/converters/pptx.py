"""Presentazioni PowerPoint (.pptx): una sezione per slide, con le note del relatore."""

from collections.abc import Iterator

import pptx
from pptx.enum.shapes import MSO_SHAPE_TYPE, PP_PLACEHOLDER
from pptx.oxml.ns import qn
from pptx.shapes.placeholder import PlaceholderPicture
from pptx.text.text import _Run

from mdma.core import markdown
from mdma.core.converters.charts import label, parse_chart, to_markdown
from mdma.core.converters.office import empty, reading
from mdma.core.detect import Source
from mdma.core.document import Document

BODY_PLACEHOLDERS = (PP_PLACEHOLDER.BODY, PP_PLACEHOLDER.OBJECT)
SAFE_LINKS = ("http://", "https://", "mailto:")


class PptxConverter:
    extensions = (".pptx",)

    def accepts(self, source: Source) -> bool:
        return source.extension in self.extensions

    def convert(self, source: Source) -> Document:
        with reading(source):
            presentation = pptx.Presentation(source.path)
            count = len(presentation.slides)
        if not count:
            raise empty(source)
        document = Document(
            title=source.path.stem, source=source.path.name, blocks=[], pages=count, total=count
        )
        document.blocks = _slides(source, presentation, document)
        return document


def _slides(source, presentation, document: Document) -> Iterator[str]:
    with reading(source):
        for number, slide in enumerate(presentation.slides, start=1):
            text = _slide(number, slide, document.warnings, source.assets)
            document.done = number
            yield text


def _slide(number, slide, warnings, store) -> str:
    title = slide.shapes.title
    heading = " ".join(title.text_frame.text.split()) if title is not None else ""
    parts = [f"## Slide {number}: {heading}\n\n" if heading else f"## Slide {number}\n\n"]
    for shape in _in_reading_order(slide.shapes):
        if title is None or shape.shape_id != title.shape_id:
            parts.append(_shape(shape, number, warnings, store))
    if slide.has_notes_slide:
        notes = slide.notes_slide.notes_text_frame
        text = notes.text.strip() if notes is not None else ""
        if text:
            text = "\n\n".join(line for line in text.splitlines() if line.strip())
            parts.append(f"### Note del relatore\n\n{text}\n\n")
    return "".join(parts)


def _in_reading_order(shapes):
    # Dall'alto in basso, da sinistra a destra: l'ordine nel file è quello di inserimento.
    return sorted(shapes, key=lambda shape: (shape.top or 0, shape.left or 0))


def _shape(shape, number, warnings, store) -> str:
    if shape.shape_type == MSO_SHAPE_TYPE.GROUP:
        inner = _in_reading_order(shape.shapes)
        return "".join(_shape(one, number, warnings, store) for one in inner)
    if shape.has_chart:
        return _chart(shape.chart, number, warnings)
    if shape.has_text_frame:
        return _text(shape)
    if shape.has_table:
        rows = [
            ["" if cell.is_spanned else cell.text for cell in row.cells] for row in shape.table.rows
        ]
        return markdown.table(rows[0], rows[1:])
    descriptions = shape._element.xpath("./*/p:cNvPr/@descr")
    description = " ".join(descriptions[0].split()) if descriptions else ""
    # Un'immagine messa in un segnaposto del modello ha un tipo suo, ma è sempre un'immagine.
    is_picture = shape.shape_type == MSO_SHAPE_TYPE.PICTURE or isinstance(shape, PlaceholderPicture)
    if store is not None and is_picture:
        if name := store.add(shape.image.blob):
            label = description.replace("[", "(").replace("]", ")") or "Immagine"
            return f"![{label}]({store.link(name)})\n\n{store.text_block(name)}"
    return f"[Immagine: {description}]\n\n" if description else ""


def _chart(chart, number, warnings) -> str:
    parsed = parse_chart(chart.part.blob)
    text = to_markdown(parsed)
    if not text:
        warnings.append(
            f"Slide {number}: {label(parsed)} non ha valori che io possa leggere, "
            "quindi non l'ho convertito."
        )
    return text


def _text(shape) -> str:
    is_list = shape.is_placeholder and shape.placeholder_format.type in BODY_PLACEHOLDERS
    text = ""
    previous_was_item = False
    for paragraph in shape.text_frame.paragraphs:
        line = _paragraph(paragraph).strip()
        if not line:
            continue
        is_item = is_list or paragraph.level > 0
        if text:
            text += "\n" if is_item and previous_was_item else "\n\n"
        indent = "  " * paragraph.level
        if is_item:
            line = indent + "- " + line.replace("\n", f"\n{indent}  ")
        text += line
        previous_was_item = is_item
    return f"{text}\n\n" if text else ""


def _paragraph(paragraph) -> str:
    """Testo, a capo manuali e campi (date, numeri di slide), nell'ordine in cui compaiono."""
    pieces = []
    for child in paragraph._p:
        if child.tag == qn("a:r"):
            pieces.append(_run(_Run(child, paragraph)))
        elif child.tag == qn("a:br"):
            pieces.append("\n")
        elif child.tag == qn("a:fld"):
            pieces.append(child.findtext(qn("a:t")) or "")
    return "\n".join(piece.strip() for piece in "".join(pieces).split("\n"))


def _run(run) -> str:
    address = run.hyperlink.address or ""
    # Solo indirizzi innocui, come per Word ed ePub: niente «javascript:» o file locali.
    if not address.lower().startswith(SAFE_LINKS) or not run.text.strip():
        return run.text
    address = address.replace(" ", "%20").replace("(", "%28").replace(")", "%29")
    return f"[{run.text}]({address})"
