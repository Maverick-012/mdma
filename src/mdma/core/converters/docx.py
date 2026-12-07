"""Documenti Word (.docx): mammoth li porta in HTML, markdownify in Markdown."""

import mammoth
from markdownify import MarkdownConverter

from mdma.core.converters.office import empty, reading
from mdma.core.detect import Source
from mdma.core.document import Document

# Lo stile «Title» di Word non è tra quelli che mammoth riconosce da solo.
STYLE_MAP = "p[style-name='Title'] => h1:fresh"


class _Markdown(MarkdownConverter):
    def convert_a(self, el, text, parent_tags):
        # I collegamenti interni (indice, note) non hanno una destinazione nel .md.
        if el.get("href", "").startswith("#"):
            return "" if text.strip() == "↑" else text
        return super().convert_a(el, text, parent_tags)

    def convert_img(self, el, text, parent_tags):
        description = " ".join(el.get("alt", "").split())
        return f"[Immagine: {description}]" if description else ""


class DocxConverter:
    extensions = (".docx",)

    def accepts(self, source: Source) -> bool:
        return source.extension in self.extensions

    def convert(self, source: Source) -> Document:
        # mammoth legge l'intero documento: i .docx non si possono elaborare a blocchi.
        with reading(source), open(source.path, "rb") as stream:
            html = mammoth.convert_to_html(
                stream,
                style_map=STYLE_MAP,
                convert_image=mammoth.images.img_element(lambda image: {"src": ""}),
            ).value
            markdown = _Markdown(heading_style="ATX", bullets="-", table_infer_header=True).convert(
                html
            )
        markdown = markdown.strip()
        if not markdown:
            raise empty(source)
        return Document(title=source.path.stem, source=source.path.name, blocks=[markdown])
