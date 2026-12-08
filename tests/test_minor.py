"""I problemi minori della revisione del 2026-12-08."""

import os
import shutil
import socket
import subprocess
from pathlib import Path

import pptx
import pypdfium2 as pdfium
import pytest
from fixtures.genera_pdf import LIBRI

from mdma import check, cli
from mdma.core import convert as convert_module
from mdma.core.convert import convert_file
from mdma.core.converters import youtube
from mdma.core.converters.pdf import MAX_PIXELS, _render
from mdma.core.errors import CorruptFileError, OcrError
from mdma.core.ocr import tesseract
from mdma.core.ocr.tesseract import TesseractEngine
from mdma.core.options import Options

ROOT = Path(__file__).parent.parent
FIXTURES = ROOT / "tests" / "fixtures"
STATIC = ROOT / "src" / "mdma" / "web" / "static"
needs_tesseract = pytest.mark.skipif(
    not TesseractEngine().is_available(), reason="Tesseract non installato"
)


def body(path):
    return path.read_text(encoding="utf-8").split("---\n\n", 1)[1]


# Link di PowerPoint


@pytest.mark.parametrize(
    ("address", "expected"),
    [
        ("javascript:alert(1)", "testo"),
        ("file:///C:/segreto.txt", "testo"),
        ("\\\\server\\condivisa\\x", "testo"),
        ("https://example.org/a (b).pdf", "[testo](https://example.org/a%20%28b%29.pdf)"),
        ("mailto:x@example.org", "[testo](mailto:x@example.org)"),
    ],
)
def test_link_di_powerpoint(tmp_path, address, expected):
    presentation = pptx.Presentation()
    slide = presentation.slides.add_slide(presentation.slide_layouts[6])
    run = slide.shapes.add_textbox(0, 0, 100, 100).text_frame.paragraphs[0].add_run()
    run.text = "testo"
    run.hyperlink.address = address
    presentation.save(tmp_path / "l.pptx")

    assert body(convert_file(tmp_path / "l.pptx")) == f"## Slide 1\n\n{expected}\n"


# Pagine PDF enormi


def test_una_pagina_enorme_non_riempie_la_memoria():
    document = pdfium.PdfDocument.new()
    document.new_page(14400, 14400)

    image = _render(document, 0)

    assert image.width * image.height <= MAX_PIXELS * 1.01


def test_una_pagina_normale_resta_a_piena_risoluzione():
    document = pdfium.PdfDocument.new()
    document.new_page(595, 842)

    assert _render(document, 0).width == 1653


# YouTube: più lingue


def info_with(*codes):
    track = [{"ext": "json3", "url": "x"}]
    return {"language": "en", "subtitles": dict.fromkeys(codes, track)}


def test_prova_le_lingue_richieste_in_ordine():
    assert youtube._choose(info_with("en"), ("it", "en"))[0] == "en"
    assert youtube._choose(info_with("en", "it"), ("it", "en"))[0] == "it"


def test_nessuna_delle_lingue_richieste():
    with pytest.raises(Exception, match="italiano o francese.*inglese"):
        youtube._choose(info_with("en"), ("it", "fr"))


def test_la_pagina_manda_le_opzioni_anche_per_i_link(tmp_path):
    import web_workers
    from fastapi.testclient import TestClient
    from test_web import BASE, HEADERS

    from mdma.web.jobs import JobManager
    from mdma.web.server import create_app

    manager = JobManager(tmp_path / "lavoro", worker=web_workers.never_ends)
    with TestClient(create_app(manager), base_url=BASE, headers=HEADERS) as client:
        response = client.post(
            "/api/youtube",
            params={"url": "https://youtu.be/abcdefghijk", "ocr": "force", "pages": "2"},
        )
        job = manager.get(response.json()["id"])
        assert (job.options.ocr, job.options.pages) == ("force", "2")
        client.post(f"/api/jobs/{job.id}/cancel")


# Server: indirizzo, porta e richieste di lettura da altri siti


def test_ascolta_solo_in_locale_anche_se_la_porta_e_occupata():
    from mdma.web.server import _listen

    with socket.socket() as busy:
        busy.bind(("127.0.0.1", 0))
        busy.listen()
        taken = busy.getsockname()[1]
        with _listen(taken) as listener:
            host, port = listener.getsockname()

    assert host == "127.0.0.1" and port != taken


@pytest.mark.parametrize(
    "headers", [{"Host": "sito-cattivo.example"}, {"Origin": "https://sito-cattivo.example"}]
)
@pytest.mark.parametrize("path", ["", "/preview", "/download"])
def test_un_altro_sito_non_puo_leggere_i_risultati(tmp_path, headers, path):
    from fastapi.testclient import TestClient
    from test_web import BASE, HEADERS, wait

    from mdma.web.jobs import JobManager
    from mdma.web.server import create_app

    manager = JobManager(tmp_path / "lavoro")
    with TestClient(create_app(manager), base_url=BASE, headers=HEADERS) as client:
        job = client.post("/api/jobs", params={"name": "a.txt"}, content=b"segreto").json()
        wait(client, job["id"])

        response = client.get(f"/api/jobs/{job['id']}{path}", headers=headers)

    assert response.status_code == 403 and "segreto" not in response.text


def test_anteprima_lunga_segnalata_come_parziale(tmp_path):
    from fastapi.testclient import TestClient
    from test_web import BASE, HEADERS, wait

    from mdma.web.jobs import JobManager
    from mdma.web.server import PREVIEW_CHARS, create_app

    manager = JobManager(tmp_path / "lavoro")
    with TestClient(create_app(manager), base_url=BASE, headers=HEADERS) as client:
        content = ("parola " * (PREVIEW_CHARS // 5)).encode()
        job = client.post("/api/jobs", params={"name": "a.txt"}, content=content).json()
        wait(client, job["id"])

        preview = client.get(f"/api/jobs/{job['id']}/preview").json()

    assert preview["truncated"] is True and len(preview["text"]) == PREVIEW_CHARS


# Errori e ripresa


@needs_tesseract
def test_con_impostazioni_diverse_le_pagine_si_rileggono(tmp_path, monkeypatch):
    original = TesseractEngine.recognize
    calls = []

    def stop_after_one(self, image, languages):
        if calls:
            raise KeyboardInterrupt
        calls.append(languages)
        return original(self, image, languages)

    source = FIXTURES / "de_scansione.pdf"
    monkeypatch.setattr(TesseractEngine, "recognize", stop_after_one)
    with pytest.raises(KeyboardInterrupt):
        convert_file(source, tmp_path, options=Options(languages=("de",), workers=1))

    calls.clear()
    monkeypatch.setattr(
        TesseractEngine,
        "recognize",
        lambda self, image, languages: calls.append(languages) or original(self, image, languages),
    )
    convert_file(source, tmp_path, options=Options(languages=("en",), workers=1))

    assert calls == [("en",)] * len(LIBRI["de"]["pagine"])


def test_pdf_protetto_da_password(tmp_path, monkeypatch):
    def locked(*args, **kwargs):
        raise pdfium.PdfiumError("Failed to load document (PDFium: Incorrect password error).")

    monkeypatch.setattr(pdfium, "PdfDocument", locked)
    source = tmp_path / "segreto.pdf"
    source.write_bytes(b"%PDF")

    with pytest.raises(CorruptFileError, match="password"):
        convert_file(source)


def test_ctrl_c_dalla_riga_di_comando(monkeypatch, capsys):
    def interrupted(*args, **kwargs):
        raise KeyboardInterrupt

    monkeypatch.setattr(cli, "convert_file", interrupted)

    assert cli.main(["x.pdf"]) == 130
    assert "riprendere" in capsys.readouterr().err


def test_tesseract_che_esce_con_errore(monkeypatch):
    result = subprocess.CompletedProcess([], 1, b"", b"immagine illeggibile")
    monkeypatch.setattr(subprocess, "run", lambda *a, **k: result)

    with pytest.raises(OcrError, match="immagine illeggibile"):
        tesseract._run(["tesseract"])


def test_tesseract_bloccato_dal_sistema(monkeypatch):
    def blocked(*args, **kwargs):
        raise OSError(4551, "Un criterio di controllo ha bloccato il file")

    monkeypatch.setattr(subprocess, "run", blocked)
    monkeypatch.setattr(tesseract, "find_executable", lambda: "C:/x/tesseract.exe")

    with pytest.raises(OcrError, match="Non riesco ad avviare Tesseract"):
        tesseract._run(["tesseract"])
    assert "non si avvia" in check.ocr_report()
    assert check.ocr_status() == 4


# Memoria


def test_la_stima_dei_token_non_carica_tutto_il_file(tmp_path, monkeypatch):
    source = tmp_path / "lungo.txt"
    source.write_text("parola " * 5000, encoding="utf-8")
    real = Path.read_text

    def guard(self, *args, **kwargs):
        assert self.name != "intero.md", "ha caricato tutto il documento in memoria"
        return real(self, *args, **kwargs)

    monkeypatch.setattr(Path, "read_text", guard)

    result = convert_module.convert_file(source, options=Options(max_tokens=100_000))

    assert result == tmp_path / "lungo.md"


# Avvio dentro lo ZIP


@pytest.mark.skipif(os.name != "nt", reason="riguarda solo avvia.bat")
def test_avvia_bat_senza_aver_estratto_lo_zip(tmp_path):
    shutil.copy(ROOT / "avvia.bat", tmp_path / "avvia.bat")

    result = subprocess.run(
        ["cmd", "/c", str(tmp_path / "avvia.bat")],
        stdin=subprocess.DEVNULL,
        capture_output=True,
        timeout=60,
    )

    assert result.returncode == 1
    assert b"estrai tutto lo ZIP" in result.stdout


# Pagina web (il comportamento si prova anche nel browser)


def test_la_pagina_annuncia_solo_i_cambi_di_stato():
    page = (STATIC / "index.html").read_text(encoding="utf-8")

    assert 'id="elenco" aria-live' not in page
    assert 'id="annunci"' in page and 'role="status"' in page
    assert 'id="anteprima-titolo" tabindex="-1"' in page
    assert 'id="anteprima-testo" tabindex="0"' in page
