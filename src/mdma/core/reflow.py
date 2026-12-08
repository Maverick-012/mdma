"""Pulizia del testo di PDF e scansioni, con regole che dipendono dalla lingua.

Word, ePub e testo semplice non passano di qui: lì il testo è già quello dell'autore.
"""

import re

CODE = re.compile(r"^\s*/?[A-Z][A-Z0-9_]{2,}\s*,\s*\S")
"""Comandi e dati come «PPATH,1,37»: non si uniscono e non si ritoccano."""
LIST_ITEM = re.compile(r"^\s*(?:[-•●▪◦*–]|\d{1,2}[.)]|[a-zA-Z]\))\s")
SOFT_HYPHEN = "\u00ad"
HYPHEN_END = re.compile(r"([^\W\d_]+(?:-[^\W\d_]+)*)[-‐\u00ad]$")
FIRST_WORD = re.compile(r"^[^\W\d_]+(?:-[^\W\d_]+)*")
# Una riga molto più corta delle altre non è andata a capo per mancanza di spazio.
SHORT_LINE = 0.6
LONG_LINE = 60
SENTENCE_END = '.:;!?”»"'
GERMAN_SUSPENDED = {"und", "oder", "bzw", "sowie", "als"}
FRENCH_HYPHEN = {
    "il", "elle", "on", "ils", "elles", "vous", "nous", "je", "tu", "ce",
    "ci", "là", "même", "mêmes", "être",
}  # fmt: skip
ELIDED = {
    "it": "l|d|un|dell|nell|all|dall|sull|coll|quell|quest|sant|c|dov|com",
    "fr": "l|d|j|n|s|c|m|t|qu|jusqu|lorsqu|puisqu",
}
# Si elide solo davanti a vocale o h.
VOWEL = "[aeiouhàâäéèêëìíîïòóôöùúûüœæ]"
# La parola (o le parole) seguite da un apice di chiusura: erano virgolette.
QUOTED = r"[^\W\d_]*(?:\s+[^\W\d_]+)*[’'](?![^\W\d_])"
SHORT_WORDS = {"sì", "si", "no", "è", "ok", "on", "ja", "so", "oh", "ah"}


def join_lines(lines: list[str], language: str | None, vocabulary: set[str]) -> str:
    """Ricompone un paragrafo: toglie gli a capo di impaginazione e la sillabazione.

    `vocabulary` sono le parole del documento (minuscole): se «termo-strutturale» compare
    altrove, il trattino a fine riga è vero e resta.
    """
    longest = max(len(line) for line in lines)
    text = lines[0]
    for previous, line in zip(lines, lines[1:], strict=False):
        hyphen = HYPHEN_END.search(previous)
        if (
            CODE.match(previous)
            or CODE.match(line)
            or LIST_ITEM.match(line)
            or (not hyphen and len(previous) < SHORT_LINE * longest)
        ):
            text += "\n" + line
        elif previous.endswith(SOFT_HYPHEN):
            # Un trattino morbido esiste solo per andare a capo: la parola è una.
            text = text[:-1] + line
        elif hyphen and (head := FIRST_WORD.match(line)):
            text = _join_hyphen(text, line, hyphen.group(1), head.group(), language, vocabulary)
        elif language in ELIDED and previous[-1:] in "'’" and previous[-2:-1].isalpha():
            text += line
        else:
            text += " " + line
    return text


def _join_hyphen(text, line, fragment, head, language, vocabulary) -> str:
    if head[0].isupper():
        return text + line  # «E-Mail»
    if language == "de" and head in GERMAN_SUSPENDED:
        return f"{text} {line}"  # «Haus- und Gartenarbeit»
    if f"{fragment}-{head}".lower() in vocabulary:
        return text + line
    if language == "fr" and head in FRENCH_HYPHEN:
        return text + line  # «peut-être», «arrive-t-il»
    return text[:-1] + line


def fix_spacing(text: str, language: str | None, from_ocr: bool) -> str:
    """Apostrofi staccati e, nel testo letto con l'OCR, spazi attorno alla punteggiatura."""
    if language in ELIDED:
        text = re.sub(
            rf"\b({ELIDED[language]})(?:\s+[’‘']\s*|‘\s*|[’']\s+)(?={VOWEL})(?!{QUOTED})",
            r"\1’",
            text,
            flags=re.IGNORECASE,
        )
    if not from_ocr or not language or CODE.match(text):
        return text
    if language == "fr":
        # In francese «: ; ! ?» vogliono uno spazio prima. Orari e indirizzi restano come sono.
        return re.sub(r"(?<=[^\s\d:;!?])[ \t]*([:;!?])(?=\s|$)", r" \1", text)
    return re.sub(r"(?<=[^\W_])[ \t]+([,;:!?.])(?=\s|$)", r"\1", text)


def is_noise(text: str) -> bool:
    """Righe isolate senza parole né numeri: di solito pezzi di figure letti come testo."""
    if any(character.isdigit() for character in text):
        return False
    words = re.findall(r"[^\W\d_]+", text)
    return not any(len(word) >= 3 or word.lower() in SHORT_WORDS for word in words)


def _continues(previous: str, following: str) -> bool:
    return (
        len(previous) >= LONG_LINE
        and previous[-1] not in SENTENCE_END
        and following[:1].islower()
        and not CODE.match(previous)
        and not CODE.match(following)
        and not LIST_ITEM.match(following)
    )


def merge_broken(paragraphs: list[list], text=str) -> list[list]:
    """Riunisce le frasi che l'OCR ha diviso in due paragrafi (righe storte o distanziate).

    `text` ricava il testo di una riga; deve dare «» per ciò che non va mai unito.
    """
    result: list[list] = []
    for paragraph in paragraphs:
        if result and _continues(text(result[-1][-1]), text(paragraph[0])):
            result[-1] = result[-1] + paragraph
        else:
            result.append(paragraph)
    return result
