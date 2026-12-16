import io
import os
import re
import time
import zipfile
from pathlib import Path
from urllib.parse import unquote

import docx
import pytest
import web_workers
from fastapi.testclient import TestClient
from fixtures.genera import TESTI
from test_images import png_file

from mdma.web.jobs import JobManager, remove_stale_workdirs, safe_name
from mdma.web.server import create_app

FIXTURES = Path(__file__).parent / "fixtures"
BASE = "http://127.0.0.1:8765"
HEADERS = {"X-MDMA": "1"}


@pytest.fixture
def make_client(tmp_path):
    clients = []

    def make(**kwargs):
        manager = JobManager(tmp_path / "lavoro", **kwargs)
        client = TestClient(create_app(manager), base_url=BASE, headers=HEADERS)
        client.__enter__()
        clients.append(client)
        client.manager = manager
        return client

    yield make
    for client in clients:
        client.__exit__(None, None, None)


@pytest.fixture
def client(make_client):
    return make_client()


def upload(client, name, content):
    response = client.post("/api/jobs", params={"name": name}, content=content)
    assert response.status_code == 201, response.text
    return response.json()["id"]


def wait(client, job_id, until=("done", "error", "cancelled"), timeout=30):
    deadline = time.monotonic() + timeout
    while time.monotonic() < deadline:
        job = client.get(f"/api/jobs/{job_id}").json()
        if job["state"] in until:
            return job
        time.sleep(0.05)
    raise AssertionError(f"il lavoro non è arrivato a {until}: {job}")


def files_in(folder):
    return sorted(path.name for path in folder.rglob("*") if path.is_file())


def test_pagina_e_risorse_servite_in_locale(client):
    page = client.get("/")

    assert page.status_code == 200
    assert "Trascina qui" in page.text
    assert "default-src 'self'" in page.headers["content-security-policy"]
    assert client.get("/static/app.js").status_code == 200
    assert client.get("/static/style.css").status_code == 200
    assert ".docx" in client.get("/api/formats").json()["extensions"]


@pytest.mark.parametrize("language", sorted(TESTI))
def test_converte_anteprima_e_scarica(client, language):
    job_id = upload(client, f"{language}.docx", (FIXTURES / f"{language}.docx").read_bytes())

    job = wait(client, job_id)

    assert job["state"] == "done", job
    assert job["output"] == f"{language}.md"
    preview = client.get(f"/api/jobs/{job_id}/preview").json()
    assert TESTI[language]["titolo"] in preview["text"]
    assert preview["truncated"] is False
    download = client.get(f"/api/jobs/{job_id}/download")
    assert download.content.decode("utf-8") == preview["text"]
    assert "attachment" in download.headers["content-disposition"]


def test_il_file_caricato_viene_cancellato(client):
    job_id = upload(client, "it.txt", b"ciao")
    wait(client, job_id)

    assert files_in(client.manager.workdir) == ["it.md"]


def test_alla_chiusura_non_resta_niente(make_client):
    client = make_client()
    wait(client, upload(client, "it.txt", b"ciao"))

    client.manager.close()

    assert not client.manager.workdir.exists()


@pytest.mark.parametrize(
    ("name", "content", "message"),
    [
        ("foto.jpg", b"\xff\xd8", "non è supportato"),
        ("rotto.docx", b"PK rotto", "danneggiato"),
        ("vuoto.txt", b"", "vuoto"),
    ],
)
def test_errori_comprensibili(client, name, content, message):
    job = wait(client, upload(client, name, content))

    assert job["state"] == "error"
    assert message in job["error"]
    assert files_in(client.manager.workdir) == []


def test_avviso_per_foglio_grande(client, tmp_path):
    import openpyxl

    workbook = openpyxl.Workbook()
    for number in range(502):
        workbook.active.append([number])
    buffer = io.BytesIO()
    workbook.save(buffer)

    job = wait(client, upload(client, "grande.xlsx", buffer.getvalue()))

    assert "diviso" in job["warnings"][0]


def test_annulla_una_conversione_in_corso(make_client):
    client = make_client(worker=web_workers.never_ends)
    job_id = upload(client, "a.txt", b"ciao")
    deadline = time.monotonic() + 30
    while client.get(f"/api/jobs/{job_id}").json()["total"] != 10:
        assert time.monotonic() < deadline
        time.sleep(0.05)

    assert client.post(f"/api/jobs/{job_id}/cancel").status_code == 200

    assert wait(client, job_id)["state"] == "cancelled"
    client.manager.join(job_id, timeout=10)
    assert files_in(client.manager.workdir) == []


def test_annulla_una_conversione_in_attesa(make_client):
    client = make_client(worker=web_workers.never_ends, parallel=1)
    first = upload(client, "a.txt", b"ciao")
    second = upload(client, "b.txt", b"ciao")

    assert client.get(f"/api/jobs/{second}").json()["state"] == "queued"
    client.post(f"/api/jobs/{second}/cancel")

    assert wait(client, second)["state"] == "cancelled"
    client.post(f"/api/jobs/{first}/cancel")


def test_processo_morto_diventa_un_errore(make_client):
    client = make_client(worker=web_workers.crashes)

    job = wait(client, upload(client, "a.txt", b"ciao"))

    assert job["state"] == "error"
    assert "interrotta" in job["error"]


def test_zip_con_piu_risultati_e_nomi_uguali(client):
    ids = [upload(client, "nota.txt", text) for text in (b"uno", b"due")]
    for job_id in ids:
        wait(client, job_id)

    response = client.get("/api/download.zip", params=[("id", i) for i in ids])

    with zipfile.ZipFile(io.BytesIO(response.content)) as archive:
        assert sorted(archive.namelist()) == ["nota (2).md", "nota.md"]
    assert not list(client.manager.workdir.glob("*.zip"))


@pytest.mark.parametrize(
    ("given", "expected"),
    [
        ("..\\..\\Windows\\a.txt", "a.txt"),
        ("../../etc/passwd", "passwd"),
        ('a<b>:"c|?*.txt', "a_b___c___.txt"),
        ("CON.txt", "_CON.txt"),
        ("..", "documento"),
        ("Città è più.docx", "Città è più.docx"),
        ("x" * 300 + ".docx", "x" * 115 + ".docx"),
    ],
)
def test_nomi_di_file_resi_sicuri(given, expected):
    assert safe_name(given) == expected


def test_lavoro_inesistente(client):
    response = client.get("/api/jobs/nonesiste")

    assert response.status_code == 404
    assert "non esiste" in response.json()["detail"]


@pytest.mark.parametrize(
    "headers",
    [
        {"X-MDMA": ""},
        {"Origin": "https://sito-cattivo.example"},
        {"Host": "sito-cattivo.example"},
    ],
)
def test_rifiuta_richieste_di_altri_siti(client, headers):
    response = client.post("/api/jobs", params={"name": "a.txt"}, content=b"x", headers=headers)

    assert response.status_code in (400, 403)
    assert files_in(client.manager.workdir) == []


def test_rimuove_solo_le_cartelle_abbandonate(tmp_path):
    old = tmp_path / "mdma-web-vecchia"
    recent = tmp_path / "mdma-web-attiva"
    other = tmp_path / "altro"
    for folder in (old, recent, other):
        folder.mkdir()
        (folder / "x").write_text("x")
    past = time.time() - 3600
    os.utime(old, (past, past))
    os.utime(other, (past, past))

    remove_stale_workdirs(tmp_path)

    assert not old.exists()
    assert recent.exists() and other.exists()


def test_nessun_errore_per_l_icona_della_pagina(client):
    assert client.get("/favicon.ico").status_code == 204


def test_opzioni_dalla_pagina(client):
    content = (FIXTURES / "it.pdf").read_bytes()
    response = client.post(
        "/api/jobs",
        params={"name": "it.pdf", "language": "it", "ocr": "off", "pages": "2"},
        content=content,
    )

    job = wait(client, response.json()["id"])

    assert job["state"] == "done", job
    assert (job["done"], job["total"]) == (1, 1)
    text = client.get(f"/api/jobs/{job['id']}/preview").json()["text"]
    assert "pagine: 1\n" in text and "lingua: it\n" in text


@pytest.mark.parametrize("params", [{"language": "es"}, {"ocr": "forse"}])
def test_opzioni_non_valide(client, params):
    response = client.post("/api/jobs", params={"name": "a.pdf", **params}, content=b"x")

    assert response.status_code == 422
    assert "non valid" in response.json()["detail"]
    assert files_in(client.manager.workdir) == []


def test_la_pagina_offre_le_opzioni(client):
    page = client.get("/").text

    for expected in ('id="lingua"', 'id="ocr"', 'id="pagine"', "Tedesco"):
        assert expected in page


def docx_with_picture(path, alt="Grafico", color="red"):
    document = docx.Document()
    document.add_paragraph("Testo")
    picture = document.add_picture(str(png_file(path.with_suffix(".png"), color)))
    picture._inline.docPr.set("descr", alt)
    document.save(path)
    return path.read_bytes()


def test_documento_con_immagini_si_scarica_in_zip(client, tmp_path):
    content = docx_with_picture(tmp_path / "doc.docx")
    job_id = upload(client, "doc.docx", content)

    job = wait(client, job_id)

    assert job["state"] == "done", job
    assert job["output"] == "doc.zip"
    response = client.get(f"/api/jobs/{job_id}/download")
    assert response.headers["content-type"] == "application/zip"
    with zipfile.ZipFile(io.BytesIO(response.content)) as archive:
        assert sorted(archive.namelist()) == ["doc.md", "doc_immagini/img-001.png"]
        assert "![Grafico](doc_immagini/img-001.png)" in archive.read("doc.md").decode()


def test_immagini_disattivate_dalla_pagina_scarica_il_solo_md(client, tmp_path):
    content = docx_with_picture(tmp_path / "doc.docx")
    response = client.post(
        "/api/jobs", params={"name": "doc.docx", "images": "false"}, content=content
    )

    job = wait(client, response.json()["id"])

    assert job["output"] == "doc.md"
    assert "[Immagine: Grafico]" in client.get(f"/api/jobs/{job['id']}/download").text


def test_zip_di_piu_file_con_lo_stesso_nome_tiene_validi_i_collegamenti(client, tmp_path):
    ids = [
        upload(client, "a.docx", docx_with_picture(tmp_path / "a.docx", "Uno", "red")),
        upload(client, "a.docx", docx_with_picture(tmp_path / "a.docx", "Due", "blue")),
    ]
    for job_id in ids:
        assert wait(client, job_id)["state"] == "done"

    response = client.get("/api/download.zip", params={"id": ids})

    with zipfile.ZipFile(io.BytesIO(response.content)) as archive:
        names = set(archive.namelist())
        markdown_files = [name for name in names if name.endswith(".md")]
        assert len(markdown_files) == 2
        for name in markdown_files:
            folder = name.rpartition("/")[0]
            link = re.search(r"\]\(([^)]+\.png)\)", archive.read(name).decode()).group(1)
            assert (f"{folder}/{unquote(link)}" if folder else unquote(link)) in names


def test_la_pagina_ha_la_casella_delle_immagini(client):
    assert 'id="immagini"' in client.get("/").text
    assert "images" in client.get("/static/app.js").text
