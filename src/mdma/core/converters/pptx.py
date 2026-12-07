"""Presentazioni PowerPoint (.pptx): una sezione per slide, con le note del relatore."""

from collections.abc import Iterator

import pptx
from pptx.enum.shapes import MSO_SHAPE_TYPE, PP_PLACEHOLDER

from mdma.core import markdown
from mdma.core.converters.office import empty, reading
from mdma.core.detect import Source
from mdma.core.document import Document

BODY_PLACEHOLDERS = (PP_PLACEHOLDER.BODY, PP_PLACEHOLDER.OBJECT)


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
            text = _slide(number, slide)
            document.done = number
            yield text


def _slide(number, slide) -> str:
    title = slide.shapes.title
    heading = " ".join(title.text_frame.text.split()) if title is not None else ""
    parts = [f"## Slide {number}: {heading}\n\n" if heading else f"## Slide {number}\n\n"]
    for shape in _in_reading_order(slide.shapes):
        if title is None or shape.shape_id != title.shape_id:
            parts.append(_shape(shape))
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


def _shape(shape) -> str:
    if shape.shape_type == MSO_SHAPE_TYPE.GROUP:
        return "".join(_shape(inner) for inner in _in_reading_order(shape.shapes))
    if shape.has_text_frame:
        return _text(shape)
    if shape.has_table:
        rows = [
            ["" if cell.is_spanned else cell.text for cell in row.cells] for row in shape.table.rows
        ]
        return markdown.table(rows[0], rows[1:])
    descriptions = shape._element.xpath("./*/p:cNvPr/@descr")
    description = " ".join(descriptions[0].split()) if descriptions else ""
    return f"[Immagine: {description}]\n\n" if description else ""


def _text(shape) -> str:
    is_list = shape.is_placeholder and shape.placeholder_format.type in BODY_PLACEHOLDERS
    text = ""
    previous_was_item = False
    for paragraph in shape.text_frame.paragraphs:
        line = "".join(_run(run) for run in paragraph.runs).strip()
        if not line:
            continue
        is_item = is_list or paragraph.level > 0
        if text:
            text += "\n" if is_item and previous_was_item else "\n\n"
        text += f"{'  ' * paragraph.level}- {line}" if is_item else line
        previous_was_item = is_item
    return f"{text}\n\n" if text else ""


def _run(run) -> str:
    address = run.hyperlink.address
    return f"[{run.text}]({address})" if address and run.text.strip() else run.text
