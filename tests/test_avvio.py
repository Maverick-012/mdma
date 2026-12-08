import os
import sys
from pathlib import Path

import pytest

ROOT = Path(__file__).parent.parent
sys.path.append(str(ROOT))

import avvio  # noqa: E402
from mdma import check  # noqa: E402
from mdma.core.ocr.tesseract import TesseractEngine  # noqa: E402


@pytest.fixture
def project(tmp_path):
    (tmp_path / "pyproject.toml").write_text("[project]\nname = 'x'\n", encoding="utf-8")
    return tmp_path


@pytest.fixture
def commands(monkeypatch):
    """Registra i comandi invece di eseguirli."""
    done = []

    def run(arguments, **kwargs):
        done.append([str(a) for a in arguments])
        if "venv" in done[-1]:
            python = avvio.venv_python(Path(done[-1][-1]))
            python.parent.mkdir(parents=True)
            python.write_text("", encoding="utf-8")
        return 0

    monkeypatch.setattr(avvio, "run", run)
    return done


def installs(commands):
    return [c for c in commands if c[1:4] == ["-m", "pip", "install"] and "-e" in c]


def test_la_prima_volta_crea_l_ambiente_e_installa(project, commands):
    avvio.prepare(project)

    assert commands[0][1:3] == ["-m", "venv"]
    assert len(installs(commands)) == 1


def test_la_seconda_volta_non_reinstalla(project, commands):
    avvio.prepare(project)
    commands.clear()

    avvio.prepare(project)

    assert installs(commands) == []
    assert not any("venv" in c for c in commands)


def test_dopo_un_aggiornamento_reinstalla(project, commands):
    avvio.prepare(project)
    commands.clear()
    (project / "pyproject.toml").write_text("[project]\nname = 'y'\n", encoding="utf-8")

    avvio.prepare(project)

    assert len(installs(commands)) == 1


def test_aggiorna_yt_dlp_dopo_due_settimane(project, commands):
    avvio.prepare(project)
    commands.clear()
    stamp = project / ".venv" / avvio.STAMP
    old = stamp.stat().st_mtime - 15 * 24 * 3600
    os.utime(stamp, (old, old))

    avvio.prepare(project)

    assert any("--upgrade" in c and "yt-dlp" in c for c in commands)


def test_installazione_fallita(project, monkeypatch):
    monkeypatch.setattr(avvio, "run", lambda arguments, **kwargs: 1)

    with pytest.raises(SystemExit, match="Non riesco"):
        avvio.prepare(project)


@pytest.mark.parametrize("version", [(2, 7), (3, 10)])
def test_python_troppo_vecchio(version):
    with pytest.raises(SystemExit, match="3.11"):
        avvio.check_version(version)


def test_python_adatto():
    avvio.check_version((3, 11))
    avvio.check_version((3, 14))


def test_avvio_non_usa_i_lanciatori_exe():
    source = (ROOT / "avvio.py").read_text(encoding="utf-8")

    assert '"-m", "mdma.web.server"' in source
    assert "mdma-web" not in source


def test_controllo_ocr_tutto_presente(monkeypatch):
    monkeypatch.setattr(TesseractEngine, "is_available", lambda self: True)
    monkeypatch.setattr(TesseractEngine, "languages", lambda self: {"it", "en", "fr", "de"})

    assert "pronto" in check.ocr_report()


def test_controllo_ocr_con_lingue_mancanti(monkeypatch):
    monkeypatch.setattr(TesseractEngine, "is_available", lambda self: True)
    monkeypatch.setattr(TesseractEngine, "languages", lambda self: {"en"})

    report = check.ocr_report()

    assert "italiano, francese, tedesco" in report and "Per installarlo" in report


def test_controllo_ocr_assente(monkeypatch):
    monkeypatch.setattr(TesseractEngine, "is_available", lambda self: False)

    report = check.ocr_report()

    assert "Tesseract non è installato" in report and "Per installarlo" in report


@pytest.mark.parametrize("name", ["avvia.bat", "avvia.sh", "avvia.command"])
def test_gli_script_chiamano_avvio(name):
    data = (ROOT / name).read_bytes()

    assert b"avvio.py" in data or b"avvia.sh" in data
    if name.endswith(".bat"):
        assert data.count(b"\r\n") == data.count(b"\n")
        assert data.isascii()
    else:
        assert b"\r" not in data


def test_licenza_e_readme():
    assert "MIT License" in (ROOT / "LICENSE").read_text(encoding="utf-8")
    readme = (ROOT / "README.md").read_text(encoding="utf-8")
    for expected in ("avvia.bat", "avvia.command", "avvia.sh", "Tesseract", "3.11"):
        assert expected in readme
    for image in ("docs/immagini/pagina.png", "docs/immagini/risultato.png"):
        assert image in readme and (ROOT / image).is_file()


@pytest.fixture
def windows(monkeypatch, project, commands):
    """Un Windows interattivo con winget e senza Tesseract; `answer` è la risposta data."""
    (project / ".venv").mkdir()
    questions = []

    def configure(answer="s", platform="win32", winget="winget", interactive=True):
        monkeypatch.setattr(avvio.sys, "platform", platform)
        monkeypatch.setattr(avvio.shutil, "which", lambda name: winget)
        monkeypatch.setattr(avvio.sys, "stdin", type("T", (), {"isatty": lambda s: interactive})())
        monkeypatch.setattr("builtins.input", lambda text: questions.append(text) or answer)
        return questions

    return configure


def installed_tesseract(commands):
    return [c for c in commands if c[0] == "winget" and "UB-Mannheim.TesseractOCR" in c]


@pytest.mark.parametrize("answer", ["s", "S", " si ", "sì"])
def test_se_accetta_installa_tesseract(project, commands, windows, answer):
    questions = windows(answer)

    avvio.offer_tesseract(project, avvio.NO_OCR)

    assert "Vuoi installarlo ora?" in questions[0]
    (command,) = installed_tesseract(commands)
    assert command[1:3] == ["install", "-i"] and command[-2:] == ["--source", "winget"]
    # Dopo l'installazione ricontrolla.
    assert commands[-1][1:] == ["-m", "mdma.check"]


@pytest.mark.parametrize("answer", ["n", "", "boh"])
def test_se_rifiuta_non_lo_richiede_piu(project, commands, windows, answer):
    questions = windows(answer)

    avvio.offer_tesseract(project, avvio.NO_OCR)
    avvio.offer_tesseract(project, avvio.NO_OCR)

    assert installed_tesseract(commands) == []
    assert len(questions) == 1


@pytest.mark.parametrize(
    ("status", "options"),
    [
        (0, {}),
        (4, {}),
        (3, {"platform": "linux"}),
        (3, {"winget": None}),
        (3, {"interactive": False}),
    ],
)
def test_quando_non_chiede_nulla(project, commands, windows, status, options):
    questions = windows(**options)

    avvio.offer_tesseract(project, status)

    assert questions == [] and installed_tesseract(commands) == []


@pytest.mark.parametrize(
    ("available", "languages", "code"),
    [(False, set(), 3), (True, {"en"}, 4), (True, {"it", "en", "fr", "de"}, 0)],
)
def test_il_controllo_dice_cosa_manca(monkeypatch, available, languages, code):
    monkeypatch.setattr(TesseractEngine, "is_available", lambda self: available)
    monkeypatch.setattr(TesseractEngine, "languages", lambda self: languages)

    assert check.ocr_status() == code
