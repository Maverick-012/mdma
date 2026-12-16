"""Da HTML a Markdown, per Word ed ePub."""

from markdownify import MarkdownConverter

from mdma.core.assets import PLACEHOLDER


class _Markdown(MarkdownConverter):
    store = None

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
        source = el.get("src", "")
        if source.startswith(PLACEHOLDER):
            # Le parentesi quadre chiuderebbero il testo del collegamento prima del tempo.
            label = description.replace("[", "(").replace("]", ")") or "Immagine"
            text = f"![{label}]({source})"
            block = self.store.text_block(source[len(PLACEHOLDER) :]) if self.store else ""
            return f"{text}\n\n{block.rstrip()}\n\n" if block else text
        return f"[Immagine: {description}]" if description else ""


def to_markdown(html: str, store=None) -> str:
    converter = _Markdown(heading_style="ATX", bullets="-", table_infer_header=True)
    converter.store = store
    return converter.convert(html).strip()
