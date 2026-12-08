"""Video YouTube: trascrizione dai sottotitoli, con yt-dlp. È l'unica funzione che usa la rete."""

import json
import re
from collections.abc import Callable, Iterator
from contextlib import contextmanager
from urllib.parse import parse_qs, urlsplit

from mdma.core.detect import Source
from mdma.core.document import Document
from mdma.core.errors import NoSubtitlesError, VideoError
from mdma.core.names import safe_name
from mdma.core.options import LANGUAGES

HOSTS = ("youtube.com", "www.youtube.com", "m.youtube.com", "music.youtube.com")
VIDEO_ID = re.compile(r"[A-Za-z0-9_-]{11}")
# Un nuovo paragrafo dopo un minuto, alla fine di una frase; comunque dopo un minuto e mezzo.
PARAGRAPH_SECONDS = 60
MAX_PARAGRAPH_SECONDS = 90
NAMES = {"it": "italiano", "en": "inglese", "fr": "francese", "de": "tedesco"}


NOT_A_VIDEO = (
    "Questo link di YouTube non porta a un singolo video (per esempio è una playlist o un "
    "canale): incolla il link di un video."
)
OTHER_SITE = "Tra i link sono supportati solo i video di YouTube."


def link_problem(text: str) -> str:
    """Perché un link che non è un video non va bene."""
    text = text.strip()
    host = (urlsplit(text if "://" in text else f"https://{text}").hostname or "").lower()
    return NOT_A_VIDEO if host == "youtu.be" or host in HOSTS else OTHER_SITE


def looks_like_link(text: str) -> bool:
    return (
        re.match(r"(?i)\s*(https?://|www\.|(m\.|music\.)?youtube\.com/|youtu\.be/)", text)
        is not None
    )


def video_url(text: str) -> str | None:
    """L'indirizzo ripulito del video, oppure `None` se il testo non è un link YouTube."""
    text = text.strip()
    if "\\" in text:
        return None
    parts = urlsplit(text if "://" in text else f"https://{text}")
    host = (parts.hostname or "").lower()
    if parts.scheme not in ("http", "https"):
        return None
    pieces = [piece for piece in parts.path.split("/") if piece]
    found = None
    if host == "youtu.be" and pieces:
        found = pieces[0]
    elif host in HOSTS:
        if pieces == ["watch"]:
            found = parse_qs(parts.query).get("v", [None])[0]
        elif len(pieces) == 2 and pieces[0] in ("shorts", "live", "embed"):
            found = pieces[1]
    if found and VIDEO_ID.fullmatch(found):
        # Si tiene solo l'identificativo: i parametri di tracciamento non servono.
        return f"https://www.youtube.com/watch?v={found}"
    return None


class _Quiet:
    def debug(self, message):
        pass

    info = warning = error = debug


@contextmanager
def open_video(url: str) -> Iterator[tuple[dict, Callable[[str], bytes]]]:
    """Informazioni sul video e funzione per scaricare una traccia di sottotitoli."""
    import yt_dlp  # lento da caricare: solo quando serve

    options = {
        "quiet": True,
        "logger": _Quiet(),
        "skip_download": True,
        "noplaylist": True,
        # Servono solo i sottotitoli: niente formati video.
        "ignore_no_formats_error": True,
        "extractor_args": {"youtube": {"skip": ["dash", "hls"]}},
        # Certificati del sistema operativo, come il browser: funziona anche dietro antivirus
        # o reti aziendali che controllano il traffico.
        "compat_opts": {"no-certifi"},
    }
    try:
        with yt_dlp.YoutubeDL(options) as downloader:
            info = downloader.extract_info(url, download=False)
            yield info, lambda address: downloader.urlopen(address).read()
    except (yt_dlp.utils.YoutubeDLError, OSError) as error:
        detail = re.sub(r"\x1b\[[0-9;]*m", "", str(error)).removeprefix("ERROR: ")
        if "429" in detail:
            raise VideoError(
                "YouTube ha rifiutato la richiesta (troppe richieste). Riprova più tardi. "
                "Succede spesso con le traduzioni automatiche: con la lingua «automatica» "
                "scarichi i sottotitoli originali."
            ) from error
        raise VideoError(
            "Non riesco ad aprire il video: controlla il link e la connessione. Il video potrebbe "
            f"essere privato o non disponibile. Dettaglio: {detail[:200]}"
        ) from error


class YouTubeConverter:
    extensions = ()

    def accepts(self, source: Source) -> bool:
        return source.url is not None

    def convert(self, source: Source) -> Document:
        with open_video(source.url) as (info, download):
            language, address, note = _choose(info, source.options.languages)
            events = json.loads(download(address)).get("events", [])

        paragraphs = _paragraphs(events)
        if not paragraphs:
            raise NoSubtitlesError("I sottotitoli di questo video sono vuoti.")

        title = " ".join((info.get("title") or "Video").split())
        document = Document(
            title=title,
            source=source.url,
            blocks=[],
            language=language,
            filename=safe_name(re.sub(r"[/\\]", "_", title)),
        )
        if info.get("channel"):
            document.metadata["canale"] = info["channel"]
        if info.get("duration"):
            document.metadata["durata"] = _time(info["duration"])
        if note:
            document.warnings.append(note)
            paragraphs.insert(0, f"> {note}")
        document.blocks = [f"{paragraph}\n\n" for paragraph in paragraphs[:-1]]
        document.blocks.append(paragraphs[-1])
        return document


def _json3(tracks: dict, code: str) -> str | None:
    """L'indirizzo della traccia per la lingua `code` (anche nella variante «de-DE»)."""
    names = [code] + [name for name in tracks if name.startswith(f"{code}-")]
    for name in names:
        if name.endswith("-orig"):
            continue
        for item in tracks.get(name, []):
            if item.get("ext") == "json3":
                return item["url"]
    return None


def _choose(info: dict, requested: tuple[str, ...]) -> tuple[str, str, str | None]:
    """Lingua, indirizzo della traccia e avviso da mostrare."""
    manual = {k: v for k, v in (info.get("subtitles") or {}).items() if k != "live_chat"}
    automatic = info.get("automatic_captions") or {}
    original_key = next((k for k in automatic if k.endswith("-orig")), None)
    spoken = (info.get("language") or original_key or "")[:2].lower() or None

    automatic_note = "Sottotitoli generati automaticamente da YouTube: possono contenere errori."

    def automatic_track(code: str) -> str | None:
        if original_key and original_key[:2] == code:
            return _json3({code: automatic[original_key]}, code)
        return _json3(automatic, code)

    def find(code: str) -> tuple[str, str, str | None] | None:
        if address := _json3(manual, code):
            return code, address, None
        if address := automatic_track(code):
            if spoken and spoken != code:
                note = "Sottotitoli in traduzione automatica: possono contenere errori."
            else:
                note = automatic_note
            return code, address, note
        return None

    if requested:
        for code in requested:
            if found := find(code):
                return found
        available = sorted(
            {NAMES[code] for code in LANGUAGES if _json3(manual, code) or automatic_track(code)}
        )
        others = f" Ci sono in: {', '.join(available)}." if available else ""
        wanted = " o ".join(NAMES[code] for code in requested)
        raise NoSubtitlesError(f"Questo video non ha sottotitoli in {wanted}.{others}")

    # Lingua originale; se non si conosce, la prima tra quelle supportate scritta a mano.
    candidates = ([spoken] if spoken else []) + [c for c in LANGUAGES if _json3(manual, c)]
    candidates += [name[:2] for name in manual]
    for code in candidates:
        if found := find(code):
            return found
    raise NoSubtitlesError("Questo video non ha sottotitoli: non si può trascrivere.")


def _time(seconds: float) -> str:
    seconds = int(seconds)
    hours, minutes, rest = seconds // 3600, seconds % 3600 // 60, seconds % 60
    return f"{hours}:{minutes:02}:{rest:02}" if hours else f"{minutes:02}:{rest:02}"


def _paragraphs(events: list[dict]) -> list[str]:
    paragraphs: list[str] = []
    words: list[str] = []
    start = 0.0
    for event in events:
        text = " ".join("".join(seg.get("utf8", "") for seg in event.get("segs", [])).split())
        if not text:
            continue
        moment = event.get("tStartMs", 0) / 1000
        elapsed = moment - start
        ends_sentence = bool(words) and words[-1].endswith((".", "!", "?", "…"))
        if words and (
            elapsed >= MAX_PARAGRAPH_SECONDS or (elapsed >= PARAGRAPH_SECONDS and ends_sentence)
        ):
            paragraphs.append(f"[{_time(start)}] {' '.join(words)}")
            words = []
        if not words:
            start = moment
        words.append(text)
    if words:
        paragraphs.append(f"[{_time(start)}] {' '.join(words)}")
    return paragraphs
