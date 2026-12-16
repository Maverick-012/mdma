import io

import pytest
from PIL import Image

from mdma.core.assets import AssetStore
from mdma.core.convert import convert_file
from mdma.core.document import Document
from mdma.core.errors import DestinationExistsError
from mdma.core.options import Options
from mdma.core.registry import Registry


def png(color, size=(100, 100)):
    buffer = io.BytesIO()
    Image.new("RGB", size, color).save(buffer, "PNG")
    return buffer.getvalue()


RED = png("red")
BLUE = png("blue")


class FakeConverter:
    """Un formato inventato: un'immagine sotto il primo titolo, e un secondo capitolo."""

    extensions = (".fake",)

    def __init__(self, chapters=2, fail=False, images=True):
        self.chapters = chapters
        self.images = images
        self.fail = fail
        self.stores = []

    def accepts(self, source):
        return source.extension == ".fake"

    def convert(self, source):
        store = source.assets
        self.stores.append(store)
        if self.fail:
            store.add(RED)
            raise RuntimeError("rotto")
        blocks = ["# Uno\n\n"]
        if store is not None and self.images:
            blocks.append(f"![foto]({store.link(store.add(RED))})\n\n")
        for number in range(1, self.chapters):
            blocks.append(f"# Capitolo {number + 1}\n\ntesto\n\n")
        return Document(title="Prova", source="x.fake", blocks=blocks, language="it")


def run(tmp_path, name="doc.fake", converter=None, options=None, **kwargs):
    source = tmp_path / name
    source.write_text("x", encoding="utf-8")
    registry = Registry()
    registry.register(converter or FakeConverter())
    out = tmp_path / "out"
    return out, convert_file(source, output_dir=out, registry=registry, options=options, **kwargs)


def test_immagine_salvata_accanto_al_md(tmp_path):
    out, result = run(tmp_path)

    assert "![foto](doc_immagini/img-001.png)" in result.read_text(encoding="utf-8")
    assert (out / "doc_immagini" / "img-001.png").read_bytes() == RED


def test_nome_con_spazi_nel_collegamento(tmp_path):
    out, result = run(tmp_path, name="il mio doc.fake")

    assert "![foto](il%20mio%20doc_immagini/img-001.png)" in result.read_text(encoding="utf-8")
    assert (out / "il mio doc_immagini" / "img-001.png").exists()


def test_diviso_in_capitoli_le_immagini_stanno_nella_cartella(tmp_path):
    out, result = run(tmp_path, options=Options(split=True))

    assert result == out / "doc"
    chapter = (result / "01-uno.md").read_text(encoding="utf-8")
    assert "![foto](immagini/img-001.png)" in chapter
    assert (result / "immagini" / "img-001.png").read_bytes() == RED
    assert not (out / "doc_immagini").exists()


def test_diviso_ma_senza_capitoli_resta_un_file_con_la_sua_cartella(tmp_path):
    out, result = run(tmp_path, converter=FakeConverter(chapters=1), options=Options(split=True))

    assert result == out / "doc.md"
    assert "![foto](doc_immagini/img-001.png)" in result.read_text(encoding="utf-8")
    assert (out / "doc_immagini" / "img-001.png").exists()
    assert not (out / "doc" / "immagini").exists()


def test_immagini_disattivate(tmp_path):
    converter = FakeConverter()

    out, result = run(tmp_path, converter=converter, options=Options(images=False))

    assert converter.stores == [None]
    assert "![" not in result.read_text(encoding="utf-8")
    assert [p.name for p in out.iterdir()] == ["doc.md"]


def test_la_cartella_temporanea_sparisce(tmp_path):
    converter = FakeConverter()

    run(tmp_path, converter=converter)

    assert not converter.stores[0].folder.exists()


def test_la_cartella_temporanea_sparisce_anche_con_un_errore(tmp_path):
    converter = FakeConverter(fail=True)

    with pytest.raises(RuntimeError):
        run(tmp_path, converter=converter)

    assert not converter.stores[0].folder.exists()


def test_cartella_immagini_esistente_non_si_tocca_e_se_ne_usa_un_altra(tmp_path):
    old = tmp_path / "out" / "doc_immagini"
    old.mkdir(parents=True)
    (old / "mio.png").write_bytes(b"importante")
    warnings = []

    out, result = run(tmp_path, on_warning=warnings.append)

    assert [p.name for p in old.iterdir()] == ["mio.png"]
    assert (old / "mio.png").read_bytes() == b"importante"
    assert (out / "doc_immagini-2" / "img-001.png").read_bytes() == RED
    assert "![foto](doc_immagini-2/img-001.png)" in result.read_text(encoding="utf-8")
    assert len(warnings) == 1 and "doc_immagini" in warnings[0] and "doc_immagini-2" in warnings[0]


def test_cartella_immagini_esistente_non_blocca_un_documento_senza_immagini(tmp_path):
    old = tmp_path / "out" / "doc_immagini"
    old.mkdir(parents=True)
    (old / "mio.png").write_bytes(b"importante")
    warnings = []

    out, result = run(tmp_path, converter=FakeConverter(images=False), on_warning=warnings.append)

    assert result == out / "doc.md"
    assert [p.name for p in old.iterdir()] == ["mio.png"]
    assert warnings == []


def test_il_md_esistente_resta_protetto(tmp_path):
    (tmp_path / "out").mkdir()
    (tmp_path / "out" / "doc.md").write_text("già qui", encoding="utf-8")

    with pytest.raises(DestinationExistsError, match="doc.md"):
        run(tmp_path)

    assert not (tmp_path / "out" / "doc_immagini").exists()


def test_con_sovrascrivi_la_cartella_immagini_viene_sostituita(tmp_path):
    old = tmp_path / "out" / "doc_immagini"
    old.mkdir(parents=True)
    (old / "vecchia.png").write_bytes(b"vecchia")

    out, _ = run(tmp_path, overwrite=True)

    assert [p.name for p in (out / "doc_immagini").iterdir()] == ["img-001.png"]


class TestAssetStore:
    def test_numera_e_usa_l_estensione_giusta(self, tmp_path):
        store = AssetStore(tmp_path)
        jpeg = io.BytesIO()
        Image.new("RGB", (80, 80), "green").save(jpeg, "JPEG")

        assert store.add(RED) == "img-001.png"
        assert store.add(jpeg.getvalue()) == "img-002.jpg"
        assert (tmp_path / "img-001.png").read_bytes() == RED

    def test_scarta_le_immagini_piccole(self, tmp_path):
        assert AssetStore(tmp_path).add(png("red", (20, 20))) is None

    def test_scarta_le_immagini_ripetute(self, tmp_path):
        store = AssetStore(tmp_path)

        assert store.add(BLUE) == "img-001.png"
        assert store.add(BLUE) is None

    def test_scarta_quello_che_non_e_un_immagine(self, tmp_path):
        assert AssetStore(tmp_path).add(b"non sono pixel") is None


def test_la_cartella_temporanea_sta_dentro_quella_di_output(tmp_path):
    # Se il lavoro viene fermato di forza, cancellando la cartella di output sparisce anche lei.
    converter = FakeConverter()

    out, _ = run(tmp_path, converter=converter)

    assert converter.stores[0].folder.parent == out


def test_il_segnaposto_cambia_a_ogni_archivio(tmp_path):
    first, second = tmp_path / "a", tmp_path / "b"
    first.mkdir()
    second.mkdir()

    one, two = AssetStore(first).link("img-001.png"), AssetStore(second).link("img-001.png")

    assert one != two
    assert one.endswith("img-001.png")
    assert not one.startswith("mdma-img:")


def test_un_testo_che_contiene_il_vecchio_segnaposto_resta_intatto(tmp_path):
    class Literal(FakeConverter):
        def convert(self, source):
            document = super().convert(source)
            document.blocks = [
                "Scrivi ![x](mdma-img:img-001.png) nel testo.\n\n",
                *document.blocks,
            ]
            return document

    out, result = run(tmp_path, converter=Literal())

    text = result.read_text(encoding="utf-8")
    assert "Scrivi ![x](mdma-img:img-001.png) nel testo." in text
    assert "![foto](doc_immagini/img-001.png)" in text
