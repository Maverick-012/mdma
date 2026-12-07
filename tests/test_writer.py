from datetime import date

import pytest

from mdma.core.document import Document
from mdma.core.writer import write_markdown


def make_document(blocks, **kwargs):
    return Document(title="Prova", source="prova.txt", blocks=blocks, **kwargs)


def test_scrive_intestazione_e_contenuto(tmp_path):
    destination = tmp_path / "prova.md"

    write_markdown(make_document(["Ciao ", "mondo"]), destination, today=date(2026, 12, 7))

    assert destination.read_text(encoding="utf-8") == (
        '---\ntitolo: "Prova"\nfonte: "prova.txt"\ndata: 2026-12-07\n---\n\nCiao mondo\n'
    )


def test_intestazione_con_lingua_e_pagine(tmp_path):
    destination = tmp_path / "prova.md"

    write_markdown(make_document(["x"], language="de", pages=3), destination)

    text = destination.read_text(encoding="utf-8")
    assert "lingua: de\n" in text
    assert "pagine: 3\n" in text


def test_caratteri_speciali_scritti_in_utf8(tmp_path):
    destination = tmp_path / "prova.md"

    write_markdown(make_document(["à è é ç ö ä ü ß"]), destination)

    assert "à è é ç ö ä ü ß".encode() in destination.read_bytes()


def test_errore_a_meta_non_lascia_file_parziali(tmp_path):
    destination = tmp_path / "prova.md"
    destination.write_text("vecchio", encoding="utf-8")

    def blocks():
        yield "inizio"
        raise RuntimeError("rotto")

    with pytest.raises(RuntimeError):
        write_markdown(make_document(blocks()), destination)

    assert destination.read_text(encoding="utf-8") == "vecchio"
    assert list(tmp_path.iterdir()) == [destination]
