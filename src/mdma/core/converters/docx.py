"""Documenti Word (.docx): mammoth li porta in HTML, poi in Markdown."""

import mammoth

from mdma.core.converters.charts import place_charts, with_chart_markers
from mdma.core.converters.equations import with_readable_equations
from mdma.core.converters.html import to_markdown
from mdma.core.converters.office import empty, reading
from mdma.core.detect import Source
from mdma.core.document import Document

# Lo stile «Title» di Word non è tra quelli che mammoth riconosce da solo.
STYLE_MAP = "p[style-name='Title'] => h1:fresh"


def _image_saver(store):
    """Salva le immagini nell'archivio e dà a mammoth il collegamento da scrivere."""

    def convert(image) -> dict:
        if store is None:
            return {"src": ""}
        with image.open() as stream:
            name = store.add(stream.read())
        return {"src": store.link(name) if name else ""}

    return convert


class DocxConverter:
    extensions = (".docx",)

    def accepts(self, source: Source) -> bool:
        return source.extension in self.extensions

    def convert(self, source: Source) -> Document:
        # mammoth legge l'intero documento: i .docx non si possono elaborare a blocchi.
        with reading(source), open(source.path, "rb") as stream:
            readable, has_equations = with_readable_equations(stream)
            readable, charts = with_chart_markers(readable)
            html = mammoth.convert_to_html(
                readable,
                style_map=STYLE_MAP,
                convert_image=mammoth.images.img_element(_image_saver(source.assets)),
            ).value
            markdown = to_markdown(html, source.assets)
        warnings: list[str] = []
        markdown = place_charts(markdown, charts, warnings) if charts else markdown
        if not markdown:
            raise empty(source)
        document = Document(title=source.path.stem, source=source.path.name, blocks=[markdown])
        document.warnings.extend(warnings)
        if has_equations:
            document.warnings.append(
                "Il documento contiene equazioni: le ho scritte su una riga (per esempio "
                "c^2 o a/b). Controllale sull'originale."
            )
        return document
