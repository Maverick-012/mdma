import subprocess
import sys
from pathlib import Path

import pytest

from mdma.core.convert import convert_file
from mdma.core.document import Document
from mdma.core.errors import (
    CorruptFileError,
    DestinationExistsError,
    EmptyFileError,
    MissingFileError,
    NotAFileError,
    OutputError,
    UnsupportedFormatError,
)
from mdma.core.registry import Registry

FIXTURES = Path(__file__).parent / "fixtures"


@pytest.mark.parametrize("language", ["it", "en", "fr", "de"])
def test_converte_un_testo_nelle_quattro_lingue(tmp_path, language):
    source = FIXTURES / f"{language}.txt"

    result = convert_file(source, output_dir=tmp_path)

    assert result == tmp_path / f"{language}.md"
    text = result.read_text(encoding="utf-8")
    assert f'titolo: "{language}"' in text
    assert f'fonte: "{language}.txt"' in text
    assert text.endswith(source.read_text(encoding="utf-8"))


def test_senza_cartella_scrive_accanto_all_originale(tmp_path):
    source = tmp_path / "Appunti.TXT"
    source.write_text("ciao", encoding="utf-8")

    assert convert_file(source) == tmp_path / "Appunti.md"


def test_crea_la_cartella_di_destinazione(tmp_path):
    result = convert_file(FIXTURES / "it.txt", output_dir=tmp_path / "nuova" / "cartella")

    assert result.is_file()


def test_il_bom_non_finisce_nel_markdown(tmp_path):
    source = tmp_path / "bom.txt"
    source.write_text("ciao", encoding="utf-8-sig")

    assert "﻿" not in convert_file(source).read_text(encoding="utf-8")


def test_file_piu_grande_di_un_blocco_resta_intero(tmp_path):
    source = tmp_path / "grande.txt"
    content = "ä riga di prova\n" * 20_000
    source.write_text(content, encoding="utf-8")

    assert convert_file(source).read_text(encoding="utf-8").endswith(content)


def test_non_sovrascrive_un_md_esistente(tmp_path):
    (tmp_path / "it.md").write_text("mio", encoding="utf-8")

    with pytest.raises(DestinationExistsError):
        convert_file(FIXTURES / "it.txt", output_dir=tmp_path)

    assert (tmp_path / "it.md").read_text(encoding="utf-8") == "mio"


def test_sovrascrive_se_richiesto(tmp_path):
    (tmp_path / "it.md").write_text("mio", encoding="utf-8")

    result = convert_file(FIXTURES / "it.txt", output_dir=tmp_path, overwrite=True)

    assert "città" in result.read_text(encoding="utf-8")


def test_file_mancante(tmp_path):
    with pytest.raises(MissingFileError, match="non esiste"):
        convert_file(tmp_path / "assente.txt")


def test_cartella_al_posto_di_un_file(tmp_path):
    with pytest.raises(NotAFileError, match="cartella"):
        convert_file(tmp_path)


def test_formato_non_supportato(tmp_path):
    source = tmp_path / "foto.jpg"
    source.write_bytes(b"\xff\xd8")

    with pytest.raises(UnsupportedFormatError, match=r"\.jpg.*\.txt"):
        convert_file(source)


@pytest.mark.parametrize("content", [b"\x00\x01\x02binario", b"citt\xe0 in latin-1"])
def test_file_corrotto_o_non_utf8(tmp_path, content):
    source = tmp_path / "rotto.txt"
    source.write_bytes(content)

    with pytest.raises(CorruptFileError, match="UTF-8"):
        convert_file(source)

    assert list(tmp_path.iterdir()) == [source]


def test_file_vuoto(tmp_path):
    source = tmp_path / "vuoto.txt"
    source.write_text("  \n\n", encoding="utf-8")

    with pytest.raises(EmptyFileError, match="vuoto"):
        convert_file(source)

    assert list(tmp_path.iterdir()) == [source]


def test_destinazione_non_scrivibile(tmp_path):
    occupied = tmp_path / "occupato"
    occupied.write_text("sono un file", encoding="utf-8")

    with pytest.raises(OutputError, match="scrivere"):
        convert_file(FIXTURES / "it.txt", output_dir=occupied)


def test_un_nuovo_formato_richiede_solo_la_registrazione(tmp_path):
    class ShoutConverter:
        extensions = (".urlo",)

        def accepts(self, source):
            return source.extension == ".urlo"

        def convert(self, source):
            text = source.path.read_text(encoding="utf-8")
            return Document(title="Urlo", source=source.path.name, blocks=[text.upper()])

    registry = Registry()
    registry.register(ShoutConverter())
    source = tmp_path / "a.urlo"
    source.write_text("ciao", encoding="utf-8")

    result = convert_file(source, registry=registry)

    assert result.read_text(encoding="utf-8").endswith("CIAO\n")


def test_il_nucleo_non_importa_interfacce():
    code = (
        "import sys, mdma.core.convert\n"
        "bad = [m for m in ('typer', 'fastapi', 'mdma.cli', 'mdma.web') if m in sys.modules]\n"
        "assert not bad, bad\n"
    )

    subprocess.run([sys.executable, "-c", code], check=True)


def test_errore_di_scrittura_riporta_il_motivo_del_sistema(tmp_path, monkeypatch):
    def denied(*args):
        raise PermissionError(13, "Accesso negato")

    monkeypatch.setattr("os.replace", denied)

    with pytest.raises(OutputError, match="Dettaglio tecnico: PermissionError.*Accesso negato"):
        convert_file(FIXTURES / "it.txt", output_dir=tmp_path)
