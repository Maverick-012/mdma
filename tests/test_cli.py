import os
import subprocess
import sys
from pathlib import Path

import pytest

from mdma import cli

FIXTURES = Path(__file__).parent / "fixtures"


def test_converte_e_dice_dove_ha_salvato(tmp_path, capsys):
    code = cli.main([str(FIXTURES / "fr.txt"), "--cartella", str(tmp_path)])

    assert code == 0
    assert str(tmp_path / "fr.md") in capsys.readouterr().out
    assert "garçon" in (tmp_path / "fr.md").read_text(encoding="utf-8")


def test_errore_dell_utente_senza_traceback(tmp_path, capsys):
    code = cli.main([str(tmp_path / "assente.txt")])

    err = capsys.readouterr().err
    assert code == 1
    assert err.startswith("Errore: ")
    assert "non esiste" in err
    assert "Traceback" not in err


def test_file_esistente_suggerisce_sovrascrivi(tmp_path, capsys):
    args = [str(FIXTURES / "it.txt"), "-o", str(tmp_path)]
    cli.main(args)

    assert cli.main(args) == 1
    assert "--sovrascrivi" in capsys.readouterr().err
    assert cli.main([*args, "--sovrascrivi"]) == 0


def test_errore_imprevisto_in_italiano(monkeypatch, capsys):
    def broken(*args, **kwargs):
        raise RuntimeError("boom")

    monkeypatch.setattr(cli, "convert_file", broken)

    assert cli.main(["x.txt"]) == 1
    assert "Errore imprevisto" in capsys.readouterr().err


@pytest.mark.parametrize("args", [[], ["--boh"], ["a.txt", "-o"], ["a.txt", "b.txt"]])
def test_comando_sbagliato_in_italiano(args, capsys):
    code = cli.main(args)

    output = capsys.readouterr()
    assert code == 2
    assert "mdma --help" in output.err
    assert "Usage" not in output.err + output.out


def test_aiuto_tutto_in_italiano(capsys):
    assert cli.main(["--help"]) == 0

    out = capsys.readouterr().out
    assert "Uso: mdma FILE" in out
    assert "--cartella" in out
    assert "Options" not in out and "Show this message" not in out


def test_nome_file_fuori_dalla_codifica_della_console(tmp_path):
    source = tmp_path / "日本.txt"
    source.write_text("ciao", encoding="utf-8")

    result = subprocess.run(
        [sys.executable, "-m", "mdma.cli", str(source)],
        env={**os.environ, "PYTHONIOENCODING": "cp1252", "PYTHONUTF8": "0"},
        capture_output=True,
    )

    assert result.returncode == 0, result.stderr
    assert (tmp_path / "日本.md").is_file()


def test_comando_sbagliato_riporta_il_dettaglio_tecnico(capsys):
    cli.main(["--boh"])

    assert "--boh" in capsys.readouterr().err
