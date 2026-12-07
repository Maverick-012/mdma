import io
import zipfile
from pathlib import Path

import pytest
from fixtures.genera_epub import CAPITOLI, page, write_epub
from fixtures.genera_pdf import LIBRI

from mdma import cli
from mdma.core.convert import convert_file
from mdma.core.errors import CorruptFileError, DestinationExistsError, EmptyFileError
from mdma.core.options import Options

FIXTURES = Path(__file__).parent / "fixtures"
LANGUAGES = sorted(LIBRI)
SPLIT = Options(split=True)


@pytest.mark.parametrize("language", LANGUAGES)
def test_epub_con_capitoli_e_indice(tmp_path, language):
    labels = CAPITOLI[language]
    steps = []

    text = convert_file(
        FIXTURES / f"{language}.epub",
        output_dir=tmp_path,
        on_progress=lambda *s: steps.append(s),
    ).read_text(encoding="utf-8")

    assert f'titolo: "{LIBRI[language]["titolo"]}"' in text
    assert f"lingua: {language}\n" in text
    assert "## Indice\n\n" + "".join(f"- {label}\n" for label in labels) in text
    assert [row for row in text.splitlines() if row.startswith("# ")] == [
        f"# {label}" for label in labels
    ]
    positions = [text.index(" ".join(page)) for page in LIBRI[language]["pagine"]]
    assert positions == sorted(positions)
    assert "- **1**\n- *2*" in text
    assert "[Immagine: schema]" in text
    assert "color: red" not in text and "c1.xhtml" not in text
    assert steps[-1] == (3, 3)


def test_piu_capitoli_nello_stesso_file(tmp_path):
    body = (
        '<h1 id="a">Primo</h1><p>testo uno</p><h1>Non in indice</h1>'
        '<p>mezzo</p><div id="b"><p>testo due</p></div>'
    )
    source = tmp_path / "unito.epub"
    write_epub(
        source,
        "Unito",
        "it",
        [("t.xhtml", page("t", body))],
        [("Primo", "t.xhtml#a"), ("Secondo", "t.xhtml#b")],
    )

    text = convert_file(source).read_text(encoding="utf-8")

    assert [row for row in text.splitlines() if row.startswith("#")] == [
        "## Indice",
        "# Primo",
        "## Non in indice",
        "# Secondo",
    ]
    assert text.index("# Secondo") < text.index("testo due")


@pytest.mark.parametrize("content", [b"PK rotto", b"non sono uno zip"])
def test_epub_danneggiato(tmp_path, content):
    source = tmp_path / "rotto.epub"
    source.write_bytes(content)

    with pytest.raises(CorruptFileError, match="danneggiato"):
        convert_file(source)


def test_epub_protetto_da_drm(tmp_path):
    source = tmp_path / "drm.epub"
    encryption = (
        '<encryption xmlns="urn:oasis:names:tc:opendocument:xmlns:container" '
        'xmlns:e="http://www.w3.org/2001/04/xmlenc#"><e:EncryptedData>'
        '<e:EncryptionMethod Algorithm="http://www.w3.org/2001/04/xmlenc#aes128-cbc"/>'
        "</e:EncryptedData></encryption>"
    )
    write_epub(
        source,
        "x",
        "it",
        [("a.xhtml", page("a", "<p>x</p>"))],
        [],
        extra={"META-INF/encryption.xml": encryption},
    )

    with pytest.raises(CorruptFileError, match="DRM"):
        convert_file(source)


def test_epub_senza_testo(tmp_path):
    source = tmp_path / "vuoto.epub"
    write_epub(source, "x", "it", [("a.xhtml", page("a", ""))], [])

    with pytest.raises(EmptyFileError, match="vuoto"):
        convert_file(source)


@pytest.mark.parametrize("language", LANGUAGES)
def test_un_file_per_capitolo(tmp_path, language):
    folder = convert_file(FIXTURES / f"{language}.epub", output_dir=tmp_path, options=SPLIT)

    assert folder == tmp_path / language
    names = sorted(path.name for path in folder.iterdir())
    assert names[0] == "00-indice.md"
    assert len(names) == 4
    index = (folder / "00-indice.md").read_text(encoding="utf-8")
    for label, name in zip(CAPITOLI[language], names[1:], strict=True):
        assert f"- [{label}]({name})" in index
        chapter = (folder / name).read_text(encoding="utf-8")
        assert chapter.startswith("---\n") and f"lingua: {language}\n" in chapter
        assert f"\n# {label}\n" in chapter
    assert list(tmp_path.iterdir()) == [folder]


def test_nomi_dei_capitoli_senza_accenti(tmp_path):
    folder = convert_file(FIXTURES / "de.epub", output_dir=tmp_path, options=SPLIT)

    assert (folder / "01-die-strasse.md").is_file()


def test_senza_capitoli_resta_un_file_unico_con_avviso(tmp_path):
    warnings = []

    result = convert_file(
        FIXTURES / "it.xlsx", output_dir=tmp_path, options=SPLIT, on_warning=warnings.append
    )

    assert result == tmp_path / "it.md"
    assert any("capitoli" in warning for warning in warnings)
    assert list(tmp_path.iterdir()) == [result]


def test_non_sovrascrive_la_cartella_e_non_tocca_i_file_altrui(tmp_path):
    source = FIXTURES / "it.epub"
    folder = convert_file(source, output_dir=tmp_path, options=SPLIT)
    (folder / "01-miei-appunti.md").write_text("mio", encoding="utf-8")
    index = (folder / "00-indice.md").read_text(encoding="utf-8")
    (folder / "00-indice.md").write_text(index + "- [Vecchio](09-vecchio.md)\n", encoding="utf-8")
    (folder / "09-vecchio.md").write_text("vecchio", encoding="utf-8")

    with pytest.raises(DestinationExistsError):
        convert_file(source, output_dir=tmp_path, options=SPLIT)

    convert_file(source, output_dir=tmp_path, options=SPLIT, overwrite=True)
    assert (folder / "01-miei-appunti.md").read_text(encoding="utf-8") == "mio"
    assert not (folder / "09-vecchio.md").exists()


def test_dividi_anche_un_word(tmp_path):
    import docx

    document = docx.Document()
    for title in ("Uno", "Due"):
        document.add_heading(title, level=1)
        document.add_paragraph(f"testo di {title}")
    source = tmp_path / "w.docx"
    document.save(source)

    folder = convert_file(source, options=SPLIT)

    assert sorted(path.name for path in folder.iterdir()) == [
        "00-indice.md",
        "01-uno.md",
        "02-due.md",
    ]


def test_dividi_dalla_riga_di_comando(tmp_path, capsys):
    code = cli.main([str(FIXTURES / "fr.epub"), "-o", str(tmp_path), "--dividi"])

    assert code == 0
    assert (tmp_path / "fr" / "00-indice.md").is_file()
    assert str(tmp_path / "fr") in capsys.readouterr().out


def test_capitoli_scaricati_come_zip_dal_web(tmp_path):
    from fastapi.testclient import TestClient
    from test_web import BASE, HEADERS, wait

    from mdma.web.jobs import JobManager
    from mdma.web.server import create_app

    manager = JobManager(tmp_path / "lavoro")
    with TestClient(create_app(manager), base_url=BASE, headers=HEADERS) as client:
        response = client.post(
            "/api/jobs",
            params={"name": "it.epub", "split": "true"},
            content=(FIXTURES / "it.epub").read_bytes(),
        )
        job = wait(client, response.json()["id"])

        assert job["state"] == "done", job
        assert job["output"] == "it.zip"
        preview = client.get(f"/api/jobs/{job['id']}/preview").json()
        assert "00" not in preview["text"][:3] and "- [La città]" in preview["text"]
        single = client.get(f"/api/jobs/{job['id']}/download")
        with zipfile.ZipFile(io.BytesIO(single.content)) as archive:
            assert "it/00-indice.md" in archive.namelist() and len(archive.namelist()) == 4
        both = client.get("/api/download.zip", params=[("id", job["id"])])
        with zipfile.ZipFile(io.BytesIO(both.content)) as archive:
            assert "it/00-indice.md" in archive.namelist()
