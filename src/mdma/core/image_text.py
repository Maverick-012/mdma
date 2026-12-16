"""Il testo scritto dentro le immagini dei documenti, letto con l'OCR.

Il motore si prepara alla prima immagine: un documento senza immagini non lo cerca nemmeno.
"""

from PIL import Image

from mdma.core.errors import OcrError
from mdma.core.language import detect_language
from mdma.core.ocr import default_engine
from mdma.core.options import LANGUAGE_NAMES, LANGUAGES, Options
from mdma.core.reflow import is_noise

LABEL = "> Testo nell'immagine:"
MIN_CHARS = 10
"""Sotto questo numero di lettere e cifre è quasi sempre una figura letta come testo."""


class ImageText:
    def __init__(self, options: Options) -> None:
        self.options = options
        self.warnings: list[str] = []
        self._engine = None
        self._languages: tuple[str, ...] = ()
        self._prepared = False
        self._decided = False
        self._failed = False

    def block(self, image: Image.Image) -> str:
        """Il testo dell'immagine come citazione Markdown, o «» se non ce n'è."""
        if not self._prepare():
            return ""
        try:
            lines = self._read(_for_ocr(image))
        except OcrError as error:
            return self._fail(str(error))
        except Exception:
            # Pillow lancia tipi diversi di eccezione su un'immagine rovinata o troncata: una
            # sola immagine illeggibile non deve fermare la conversione dell'intero documento.
            return self._fail("Qualche immagine è rovinata o in un formato che non so leggere.")
        return _quote(lines)

    def _fail(self, detail: str) -> str:
        if not self._failed:
            self._failed = True
            self.warnings.append(
                f"Non sono riuscito a leggere il testo di alcune immagini. {detail}"
            )
        return ""

    def _read(self, picture: Image.Image) -> list[dict]:
        lines = self._engine.recognize(picture, self._languages)
        if not self._decided:
            # Con le lingue insieme si sbagliano gli accenti: alla prima immagine con abbastanza
            # testo si riconosce la lingua e si rilegge, poi tutte le altre usano quella.
            language = detect_language([" ".join(line["t"] for line in lines)])
            if language:
                self._decided = True
                if language in self._languages and self._languages != (language,):
                    self._languages = (language,)
                    lines = self._engine.recognize(picture, self._languages)
        return lines

    def _prepare(self) -> bool:
        if self._prepared:
            return self._engine is not None
        self._prepared = True
        if self.options.ocr == "off":
            return False
        engine = default_engine()
        installed = engine.languages() if engine.is_available() else set()
        if not installed:
            self.warnings.append(
                "Le immagini del documento possono contenere testo che non ho letto: "
                f"{engine.name} non è installato. {engine.install_help()}"
            )
            return False
        wanted = self.options.languages or LANGUAGES
        missing = [LANGUAGE_NAMES[code] for code in wanted if code not in installed]
        if missing:
            self.warnings.append(
                f"Per leggere il testo nelle immagini manca il pacchetto lingua per "
                f"{', '.join(missing)}: uso le altre lingue. {engine.install_help()}"
            )
        self._languages = tuple(code for code in wanted if code in installed) or tuple(
            sorted(installed)
        )
        self._decided = len(self.options.languages) == 1
        self._engine = engine
        return True


def _for_ocr(image: Image.Image) -> Image.Image:
    """In scala di grigi, con la trasparenza resa come sfondo bianco."""
    if image.mode in ("RGBA", "LA", "P"):
        image = image.convert("RGBA")
        background = Image.new("RGBA", image.size, "white")
        image = Image.alpha_composite(background, image)
    return image.convert("L")


def _quote(lines: list[dict]) -> str:
    paragraphs: dict[int, list[str]] = {}
    for line in lines:
        paragraphs.setdefault(line["p"], []).append(line["t"])
    kept = [
        " ".join(" ".join(text.split()) for text in texts)
        for texts in paragraphs.values()
        if not all(is_noise(text) for text in texts)
    ]
    if sum(character.isalnum() for text in kept for character in text) < MIN_CHARS:
        return ""
    rows = "\n>\n".join(f"> {text}" for text in kept)
    return f"{LABEL}\n{rows}\n\n"
