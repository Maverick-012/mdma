"""Da HTML a Markdown, per Word ed ePub."""

from markdownify import MarkdownConverter


class _Markdown(MarkdownConverter):
    def convert_a(self, el, text, parent_tags):
        # I collegamenti interni (indice, note, altri capitoli) non hanno una destinazione.
        href = el.get("href", "")
        if not href.startswith(("http://", "https://", "mailto:")):
            return "" if text.strip() == "↑" else text
        return super().convert_a(el, text, parent_tags)

    def convert_td(self, el, text, parent_tags):
        # Una «|» nel testo di una cella aggiungerebbe una colonna.
        return super().convert_td(el, text.replace("|", "\\|"), parent_tags)

    def convert_th(self, el, text, parent_tags):
        return super().convert_th(el, text.replace("|", "\\|"), parent_tags)

    def convert_img(self, el, text, parent_tags):
        description = " ".join(el.get("alt", "").split())
        return f"[Immagine: {description}]" if description else ""


def to_markdown(html: str) -> str:
    converter = _Markdown(heading_style="ATX", bullets="-", table_infer_header=True)
    return converter.convert(html).strip()
