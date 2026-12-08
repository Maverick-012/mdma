"""Senza rete: le risposte imitano quelle di YouTube lette con yt-dlp."""

import json
from contextlib import contextmanager

import pytest
from fixtures.genera_pdf import LIBRI

from mdma import cli
from mdma.core.convert import convert_file
from mdma.core.converters import youtube
from mdma.core.errors import (
    DestinationExistsError,
    NoSubtitlesError,
    UnsupportedFormatError,
    VideoError,
)
from mdma.core.options import Options

URL = "https://youtu.be/abcdefghijk?si=tracciamento"
CLEAN_URL = "https://www.youtube.com/watch?v=abcdefghijk"


def json3(*events):
    """Eventi (secondi, testo) nel formato dei sottotitoli di YouTube."""
    return json.dumps(
        {
            "wireMagic": "pb3",
            "events": [{"tStartMs": 0, "dDurationMs": 1, "id": 1}]
            + [
                {"tStartMs": int(start * 1000), "segs": [{"utf8": part} for part in (text, "")]}
                for start, text in events
            ]
            + [{"tStartMs": 1, "aAppend": 1, "segs": [{"utf8": "\n"}]}],
        }
    ).encode()


def track(name):
    return [{"ext": "vtt", "url": f"x://{name}.vtt"}, {"ext": "json3", "url": f"x://{name}"}]


@pytest.fixture
def video(monkeypatch):
    """Configura un video finto: video(info, {nome_traccia: contenuto})."""
    opened = []

    def configure(info=None, tracks=None, error=None):
        details = {
            "title": "Un video: prova / con segni?",
            "channel": "Canale di prova",
            "duration": 3725,
            "language": "it",
            "subtitles": {},
            "automatic_captions": {},
            **(info or {}),
        }

        @contextmanager
        def fake(url):
            opened.append(url)
            if error:
                raise error
            yield details, lambda address: (tracks or {})[address.removeprefix("x://")]

        monkeypatch.setattr(youtube, "open_video", fake)
        return opened

    return configure


def convert(tmp_path, warnings=None, **options):
    result = convert_file(
        URL,
        output_dir=tmp_path,
        options=Options(**options),
        on_warning=None if warnings is None else warnings.append,
    )
    return result, result.read_text(encoding="utf-8")


@pytest.mark.parametrize("language", sorted(LIBRI))
def test_trascrizione_nella_lingua_originale(tmp_path, video, language):
    lines = LIBRI[language]["pagine"][0]
    opened = video(
        {"language": language, "subtitles": {language: track("giusta"), "ja": track("altra")}},
        {"giusta": json3(*enumerate(lines))},
    )

    _, text = convert(tmp_path)

    assert opened == [CLEAN_URL]
    assert f"lingua: {language}\n" in text
    assert f"[00:00] {' '.join(lines)}\n" in text


def test_metadati_e_nome_del_file(tmp_path, video):
    video({"subtitles": {"it": track("it")}}, {"it": json3((0, "ciao"))})

    result, text = convert(tmp_path)

    assert result.name == "Un video_ prova _ con segni_.md"
    assert text.startswith(
        '---\ntitolo: "Un video: prova / con segni?"\n'
        f'fonte: "{CLEAN_URL}"\ncanale: "Canale di prova"\ndurata: "1:02:05"\nlingua: it\n'
    )


def test_paragrafi_con_il_minuto(tmp_path, video):
    video(
        {"subtitles": {"it": track("it")}},
        {
            "it": json3(
                (0, "uno"),
                (30, "due."),
                (65, "tre."),
                (70, "quattro"),
                (170, "cinque"),
                (3600, "sei"),
            )
        },
    )

    _, text = convert(tmp_path)

    body = text.split("---\n\n", 1)[1]
    assert body == ("[00:00] uno due.\n\n[01:05] tre. quattro\n\n[02:50] cinque\n\n[1:00:00] sei\n")


def test_preferisce_i_sottotitoli_scritti_a_mano(tmp_path, video):
    video(
        {"subtitles": {"it-IT": track("mano")}, "automatic_captions": {"it-orig": track("auto")}},
        {"mano": json3((0, "scritti")), "auto": json3((0, "generati"))},
    )
    warnings = []

    _, text = convert(tmp_path, warnings)

    assert "scritti" in text and warnings == []


def test_sottotitoli_automatici_segnalati(tmp_path, video):
    video(
        {"language": None, "automatic_captions": {"de-orig": track("a"), "it": track("t")}},
        {"a": json3((0, "Hallo zusammen")), "t": json3((0, "Ciao a tutti"))},
    )
    warnings = []

    _, text = convert(tmp_path, warnings)

    assert "Hallo zusammen" in text and "lingua: de\n" in text
    assert "automaticamente" in warnings[0]
    assert f"> {warnings[0]}" in text


def test_traduzione_su_richiesta(tmp_path, video):
    video(
        {
            "language": "en",
            "subtitles": {"en": track("en")},
            "automatic_captions": {"en-orig": track("en"), "it": track("it")},
        },
        {"en": json3((0, "hello")), "it": json3((0, "ciao"))},
    )
    warnings = []

    _, text = convert(tmp_path, warnings, languages=("it",))

    assert "ciao" in text and "lingua: it\n" in text
    assert "traduzione automatica" in warnings[0]


def test_lingua_richiesta_che_non_esiste(tmp_path, video):
    video({"subtitles": {"en": track("en")}}, {})

    with pytest.raises(NoSubtitlesError, match="francese.*inglese"):
        convert(tmp_path, languages=("fr",))


def test_video_senza_sottotitoli(tmp_path, video):
    video({"subtitles": {"live_chat": [{"ext": "json", "url": "x://c"}]}})

    with pytest.raises(NoSubtitlesError, match="non ha sottotitoli"):
        convert(tmp_path)

    assert list(tmp_path.iterdir()) == []


def test_sottotitoli_vuoti(tmp_path, video):
    video({"subtitles": {"it": track("it")}}, {"it": json3()})

    with pytest.raises(NoSubtitlesError, match="vuoti"):
        convert(tmp_path)


def test_video_non_disponibile(tmp_path, video):
    video(error=VideoError("Non riesco ad aprire il video"))

    with pytest.raises(VideoError, match="Non riesco"):
        convert(tmp_path)


def test_non_sovrascrive(tmp_path, video):
    video({"subtitles": {"it": track("it")}}, {"it": json3((0, "ciao"))})
    convert(tmp_path)

    with pytest.raises(DestinationExistsError):
        convert(tmp_path)


@pytest.mark.parametrize(
    "url",
    [
        "https://www.youtube.com/watch?v=abcdefghijk&list=PL123&t=9s",
        "http://m.youtube.com/watch?v=abcdefghijk",
        "https://youtube.com/shorts/abcdefghijk",
        "https://www.youtube.com/live/abcdefghijk?feature=share",
        "https://www.youtube.com/embed/abcdefghijk",
        "youtu.be/abcdefghijk",
        "  https://music.youtube.com/watch?v=abcdefghijk  ",
    ],
)
def test_riconosce_i_link(url):
    assert youtube.video_url(url) == CLEAN_URL


@pytest.mark.parametrize(
    "url",
    [
        "https://vimeo.com/123",
        "https://youtube.com.example.org/watch?v=abcdefghijk",
        "https://www.youtube.com/playlist?list=PL123",
        "https://www.youtube.com/watch?v=corto",
        "relazione.docx",
        r"C:\cartella\youtu.be\file.txt",
    ],
)
def test_non_e_un_video(url):
    assert youtube.video_url(url) is None


def test_link_di_un_altro_sito(tmp_path):
    with pytest.raises(UnsupportedFormatError, match="YouTube"):
        convert_file("https://vimeo.com/123", output_dir=tmp_path)


def test_dalla_riga_di_comando(tmp_path, video, capsys):
    video({"subtitles": {"it": track("it")}}, {"it": json3((0, "ciao"))})

    assert cli.main([URL, "-o", str(tmp_path)]) == 0
    assert "Fatto: " in capsys.readouterr().out
    assert len(list(tmp_path.glob("*.md"))) == 1


def test_dalla_pagina_web(tmp_path, video):
    import web_workers
    from fastapi.testclient import TestClient
    from test_web import BASE, HEADERS, wait

    from mdma.web.jobs import JobManager, convert_worker
    from mdma.web.server import create_app

    # Un lavoratore finto: il test non deve mai contattare YouTube.
    manager = JobManager(tmp_path / "lavoro", worker=web_workers.never_ends)
    with TestClient(create_app(manager), base_url=BASE, headers=HEADERS) as client:
        bad = client.post("/api/youtube", params={"url": "https://vimeo.com/1"})
        assert bad.status_code == 422 and "YouTube" in bad.json()["detail"]
        # Nel server si controlla solo l'avvio del lavoro...
        response = client.post("/api/youtube", params={"url": URL})
        assert response.status_code == 201 and response.json()["name"] == CLEAN_URL
        client.post(f"/api/jobs/{response.json()['id']}/cancel")
        wait(client, response.json()["id"])

    # ...e il lavoratore si prova nello stesso processo.
    video({"subtitles": {"it": track("it")}}, {"it": json3((0, "ciao"))})
    messages = []
    pipe = type("Pipe", (), {"send": staticmethod(messages.append)})
    convert_worker(CLEAN_URL, tmp_path / "uscita", pipe, Options())
    assert messages[-1] == ("done", "Un video_ prova _ con segni_.md")


def test_la_pagina_ha_il_campo_per_il_link():
    from pathlib import Path

    page = Path(youtube.__file__).parents[2] / "web" / "static" / "index.html"

    assert 'id="link"' in page.read_text(encoding="utf-8")


@pytest.mark.parametrize(
    ("detail", "expected"),
    [("HTTP Error 429: Too Many Requests", "troppe richieste"), ("Private video", "privato")],
)
def test_messaggio_giusto_quando_youtube_rifiuta(monkeypatch, detail, expected):
    import yt_dlp

    def refuse(self, *args, **kwargs):
        raise yt_dlp.utils.DownloadError(f"ERROR: {detail}")

    monkeypatch.setattr(yt_dlp.YoutubeDL, "extract_info", refuse)

    with pytest.raises(VideoError, match=expected):
        with youtube.open_video(CLEAN_URL):
            pass
