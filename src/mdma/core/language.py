"""Rilevamento della lingua tra italiano, inglese, francese e tedesco."""

from collections.abc import Iterable

from langdetect import DetectorFactory, detect_langs
from langdetect.lang_detect_exception import LangDetectException

from mdma.core.options import LANGUAGES

# Senza seme langdetect può dare risposte diverse sullo stesso testo.
DetectorFactory.seed = 0
MIN_LETTERS = 40
MIN_SHARE = 0.6


def detect_language(samples: Iterable[str]) -> str | None:
    """La lingua prevalente tra i campioni, o `None` se il risultato è incerto.

    Ogni campione vota in proporzione alle sue lettere: una pagina piena di comandi in
    inglese non ribalta un libro scritto in italiano.
    """
    votes = dict.fromkeys(LANGUAGES, 0.0)
    total = 0
    for text in samples:
        letters = sum(character.isalpha() for character in text)
        if letters < MIN_LETTERS:
            continue
        try:
            found = detect_langs(text)
        except LangDetectException:
            continue
        total += letters
        for guess in found:
            if guess.lang in votes:
                votes[guess.lang] += guess.prob * letters
    if not total:
        return None
    best = max(votes, key=votes.get)
    return best if votes[best] / total >= MIN_SHARE else None
