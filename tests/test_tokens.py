import re
from pathlib import Path

import pytest

from mdma import cli
from mdma.core.convert import convert_file
from mdma.core.errors import InvalidOptionError
from mdma.core.options import DEFAULT_TOKENS, Options, parse_tokens
from mdma.core.split import estimate_tokens

FIXTURES = Path(__file__).parent / "fixtures"
LIMIT = 500


def body(path):
    return path.read_text(encoding="utf-8").split("---\n\n", 1)[1]


def parts(folder):
    return sorted(p for p in folder.iterdir() if p.name != "00-indice.md")


def words(text):
    """Le parole del documento, senza le righe aggiunte dalla divisione."""
    lines = [x for x in text.splitlines() if not x.startswith("> Continua da:")]
    return re.findall(r"w\d+", " ".join(lines))


def make(tmp_path, content):
    source = tmp_path / "lungo.txt"
    source.write_text(content, encoding="utf-8")
    return source


def paragraphs(start, count):
    return "".join(
        " ".join(f"w{start * 1000 + n * 40 + i}" for i in range(40)) + ".\n\n" for n in range(count)
    )


def test_nessun_blocco_supera_il_limite_e_nulla_va_perso(tmp_path):
    content = "# Uno\n\n" + paragraphs(1, 12) + "## Due\n\n" + paragraphs(2, 12)
    source = make(tmp_path, content)

    folder = convert_file(source, output_dir=tmp_path / "out", options=Options(max_tokens=LIMIT))

    files = parts(folder)
    assert len(files) > 2
    for path in files:
        assert estimate_tokens(path.read_text(encoding="utf-8")) <= LIMIT, path.name
        assert not body(path).rstrip().splitlines()[-1].startswith("#")
    assert words("".join(body(p) for p in files)) == words(content)
    index = (folder / "00-indice.md").read_text(encoding="utf-8")
    assert all(f"]({p.name})" in index for p in files)


def test_le_parti_successive_dicono_sotto_quale_titolo_si_trovano(tmp_path):
    source = make(tmp_path, "# Libro\n\n## Capitolo\n\n" + paragraphs(1, 30))

    folder = convert_file(source, output_dir=tmp_path / "out", options=Options(max_tokens=LIMIT))

    assert body(parts(folder)[1]).startswith("> Continua da: Libro > Capitolo\n\n")


def test_una_tabella_lunga_ripete_l_intestazione(tmp_path):
    rows = "".join(f"| w{n} | valore {n} |\n" for n in range(300))
    source = make(tmp_path, "| nome | dato |\n| --- | --- |\n" + rows)

    folder = convert_file(source, output_dir=tmp_path / "out", options=Options(max_tokens=LIMIT))

    files = parts(folder)
    assert all("| nome | dato |\n| --- | --- |\n" in body(p) for p in files)
    assert words("".join(body(p) for p in files)) == [f"w{n}" for n in range(300)]
    assert all(estimate_tokens(p.read_text(encoding="utf-8")) <= LIMIT for p in files)


def test_una_riga_enorme_si_taglia_tra_le_parole(tmp_path):
    content = " ".join(f"w{n}" for n in range(2000))
    source = make(tmp_path, content)

    folder = convert_file(source, output_dir=tmp_path / "out", options=Options(max_tokens=LIMIT))

    files = parts(folder)
    assert words("".join(body(p) for p in files)) == words(content)
    assert all(estimate_tokens(p.read_text(encoding="utf-8")) <= LIMIT for p in files)


def test_un_documento_corto_resta_un_file(tmp_path):
    result = convert_file(
        FIXTURES / "it.docx", output_dir=tmp_path, options=Options(max_tokens=DEFAULT_TOKENS)
    )

    assert result == tmp_path / "it.md"
    assert list(tmp_path.iterdir()) == [result]


def test_capitoli_e_limite_insieme(tmp_path):
    source = make(tmp_path, "# Uno\n\n" + paragraphs(1, 2) + "# Due\n\n" + paragraphs(2, 25))

    folder = convert_file(
        source, output_dir=tmp_path / "out", options=Options(split=True, max_tokens=LIMIT)
    )

    names = [p.name for p in parts(folder)]
    assert names[0] == "01-uno.md"
    assert len(names) > 3 and all("-due" in name for name in names[1:])


@pytest.mark.parametrize(("text", "expected"), [("6000", 6000), (" 500 ", 500), (None, None)])
def test_limite_valido(text, expected):
    assert parse_tokens(text) == expected


@pytest.mark.parametrize("text", ["499", "abc", "-1", "6.5"])
def test_limite_non_valido(text):
    with pytest.raises(InvalidOptionError, match="token"):
        parse_tokens(text)


@pytest.mark.parametrize(("args", "split"), [(["--blocchi"], False), (["--token", "500"], True)])
def test_dalla_riga_di_comando(tmp_path, args, split):
    source = make(tmp_path, paragraphs(1, 30))

    assert cli.main([str(source), "-o", str(tmp_path / "out"), *args]) == 0
    # Con 6000 token il testo ci sta tutto; con 500 va diviso.
    assert (tmp_path / "out" / "lungo").is_dir() is split


def test_dalla_pagina_web(tmp_path):
    from fastapi.testclient import TestClient
    from test_web import BASE, HEADERS, wait

    from mdma.web.jobs import JobManager
    from mdma.web.server import create_app

    manager = JobManager(tmp_path / "lavoro")
    with TestClient(create_app(manager), base_url=BASE, headers=HEADERS) as client:
        page = client.get("/").text
        assert 'id="blocchi"' in page and 'value="6000"' in page
        content = paragraphs(1, 30).encode()
        response = client.post(
            "/api/jobs", params={"name": "a.txt", "tokens": "500"}, content=content
        )
        job = wait(client, response.json()["id"])
        assert job["output"] == "a.zip", job
        bad = client.post("/api/jobs", params={"name": "a.txt", "tokens": "10"}, content=b"x")
        assert bad.status_code == 422


def test_senza_titoli_l_indice_numera_soltanto(tmp_path):
    source = make(tmp_path, paragraphs(1, 30))

    folder = convert_file(source, output_dir=tmp_path / "out", options=Options(max_tokens=LIMIT))

    index = (folder / "00-indice.md").read_text(encoding="utf-8")
    assert "- [Parte 1](01-parte.md)\n- [Parte 2](02-parte.md)\n" in index
