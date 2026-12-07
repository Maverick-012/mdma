import random
import string
import time

from mdma.core.cleaning import remove_running_lines


def test_testate_in_un_libro_lungo_senza_rallentare():
    random.seed(1)

    def sentence():
        words = ("".join(random.choices(string.ascii_lowercase, k=6)) for _ in range(8))
        return " ".join(words)

    def line(text):
        return {"k": "line", "t": text, "s": 0, "p": 0}

    header = "Manuale di prova per i libri molto lunghi"
    pages = [[line(header), line(sentence()), line(sentence())] for _ in range(600)]

    start = time.perf_counter()
    cleaned = remove_running_lines(pages)

    assert time.perf_counter() - start < 10
    assert all(len(page) == 2 for page in cleaned)
