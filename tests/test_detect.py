from mdma.core.detect import inspect_source


def test_rileva_estensione_minuscola_e_inizio_del_contenuto(tmp_path):
    path = tmp_path / "Libro.PDF"
    path.write_bytes(b"%PDF-1.7" + b"x" * 10_000)

    source = inspect_source(path)

    assert source.extension == ".pdf"
    assert source.head.startswith(b"%PDF-1.7")
    assert len(source.head) == 4096
