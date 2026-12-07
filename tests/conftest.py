import pytest


@pytest.fixture(autouse=True)
def isolated_cache(tmp_path_factory, monkeypatch):
    """I test non toccano mai le pagine salvate dall'utente."""
    monkeypatch.setenv("MDMA_CACHE_DIR", str(tmp_path_factory.mktemp("cache")))
