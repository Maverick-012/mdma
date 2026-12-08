import os

import pytest


@pytest.fixture(autouse=True)
def isolated_cache(tmp_path_factory, monkeypatch):
    """I test non toccano mai le pagine salvate dall'utente."""
    monkeypatch.setenv("MDMA_CACHE_DIR", str(tmp_path_factory.mktemp("cache")))


def pytest_configure(config):
    if os.environ.get("MDMA_REQUIRE_OCR"):
        from mdma.core.ocr.tesseract import TesseractEngine

        missing = {"it", "en", "fr", "de"} - TesseractEngine().languages()
        if missing:
            raise pytest.UsageError(f"Tesseract assente o senza le lingue: {sorted(missing)}")
