from pathlib import Path

import pytest

from mdma.core.convert import convert_file

FIXTURES = Path(__file__).parent / "fixtures"


@pytest.mark.parametrize(("name", "total"), [("it.pptx", 2), ("it.xlsx", 3)])
def test_avanzamento_per_slide_e_per_foglio(tmp_path, name, total):
    steps = []

    convert_file(FIXTURES / name, output_dir=tmp_path, on_progress=lambda *s: steps.append(s))

    assert steps[-1] == (total, total)
    assert [done for done, _ in steps] == sorted(done for done, _ in steps)


def test_senza_unita_note_non_riporta_avanzamento(tmp_path):
    steps = []

    convert_file(FIXTURES / "it.docx", output_dir=tmp_path, on_progress=lambda *s: steps.append(s))

    assert steps == []
