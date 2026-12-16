"""Ingresso da riga di comando."""

import re
import sys
import time
from pathlib import Path
from typing import Annotated

import typer

from mdma.core.convert import convert_file
from mdma.core.errors import DestinationExistsError, InvalidOptionError, MdmaError
from mdma.core.options import DEFAULT_TOKENS, Options, parse_languages, parse_tokens

# typer genera aiuto ed errori di sintassi in inglese: li sostituiamo con i nostri.
HELP = """Uso: mdma FILE [OPZIONI]

Converte un documento, o un link YouTube, in un file Markdown (.md).

Opzioni:
  -o, --cartella CARTELLA  dove salvare il .md (predefinito: accanto all'originale)
  --sovrascrivi            sostituisce il .md se esiste già
  --dividi                 un file per capitolo, in una cartella con l'indice
  --blocchi                blocchi adatti a un modello AI (circa 6000 token ciascuno)
  --token NUMERO           come --blocchi, con il limite che scegli tu
  --lingua LINGUE          it, en, fr, de (anche più di una: it,en); predefinito: auto
  --ocr MODO               auto (predefinito), si (tutte le pagine), no
  --pagine INTERVALLO      solo alcune pagine di un PDF, per esempio 1-10,15
  --senza-immagini         non estrae le immagini dei documenti (e il testo che contengono)
  --help                   mostra questo aiuto
"""

OCR_CHOICES = {"auto": "auto", "si": "force", "sì": "force", "no": "off"}

app = typer.Typer(add_completion=False)


def _show_help(requested: bool) -> None:
    if requested:
        typer.echo(HELP, nl=False)
        raise typer.Exit()


@app.command(add_help_option=False)
def convert(
    file: str,
    folder: Annotated[Path | None, typer.Option("--cartella", "-o")] = None,
    overwrite: Annotated[bool, typer.Option("--sovrascrivi")] = False,
    language: Annotated[str | None, typer.Option("--lingua")] = None,
    ocr: Annotated[str, typer.Option("--ocr")] = "auto",
    pages: Annotated[str | None, typer.Option("--pagine")] = None,
    split: Annotated[bool, typer.Option("--dividi")] = False,
    no_images: Annotated[bool, typer.Option("--senza-immagini")] = False,
    chunks: Annotated[bool, typer.Option("--blocchi")] = False,
    tokens: Annotated[str | None, typer.Option("--token")] = None,
    show_help: Annotated[bool, typer.Option("--help", callback=_show_help, is_eager=True)] = False,
) -> None:
    try:
        if ocr.lower() not in OCR_CHOICES:
            raise InvalidOptionError(f"Valore «{ocr}» non valido per --ocr: usa auto, si o no.")
        options = Options(
            languages=parse_languages(language),
            ocr=OCR_CHOICES[ocr.lower()],
            pages=pages,
            split=split,
            images=not no_images,
            max_tokens=parse_tokens(tokens) or (DEFAULT_TOKENS if chunks else None),
        )
        destination = convert_file(
            file,
            output_dir=folder,
            overwrite=overwrite,
            options=options,
            on_warning=_warn,
            on_progress=_Progress(),
        )
    except KeyboardInterrupt:
        typer.echo(
            "\nConversione interrotta. Le pagine già lette sono salvate: rilancia il comando "
            "per riprendere.",
            err=True,
        )
        raise typer.Exit(130) from None
    except DestinationExistsError as error:
        _fail(f"{error} Per sostituirlo aggiungi --sovrascrivi.")
    except MdmaError as error:
        _fail(str(error))
    except Exception as error:
        _fail(f"Errore imprevisto durante la conversione ({type(error).__name__}: {error}).")
    typer.echo(f"Fatto: {destination}")


class _Progress:
    """Scrive «Pagina 3 di 100» sulla stessa riga, con il tempo che manca."""

    def __init__(self) -> None:
        self._first: tuple[float, int] | None = None

    def __call__(self, done: int, total: int) -> None:
        now = time.monotonic()
        if self._first is None:
            self._first = (now, done)
        started, initial = self._first
        remaining = ""
        if initial < done < total and now - started > 3:
            seconds = (now - started) / (done - initial) * (total - done)
            remaining = f", circa {_duration(seconds)} rimanenti"
        end = "\n" if done == total else ""
        if done != getattr(self, "_last", None):
            typer.echo(f"\rAvanzamento: {done} di {total}{remaining}    {end}", err=True, nl=False)
            self._last = done


def _duration(seconds: float) -> str:
    return f"{round(seconds)} secondi" if seconds < 90 else f"{round(seconds / 60)} minuti"


def _warn(message: str) -> None:
    typer.echo(f"Avviso: {message}", err=True)


def _fail(message: str) -> None:
    typer.echo(f"Errore: {message}", err=True)
    raise typer.Exit(1)


# I messaggi di typer più comuni, tradotti.
SYNTAX_ERRORS = (
    (r"No such option: (\S+).*", r"Opzione sconosciuta: \1."),
    (
        r"Got unexpected extra arguments? ?(?:\(s\))? \((.*)\).*",
        r"Si può convertire un solo file alla volta. In più: \1.",
    ),
    (r"Missing argument.*", "Manca il file da convertire."),
    (r"Option '(\S+)' requires an argument.*", r"L'opzione \1 vuole un valore."),
)


def _translate(message: str) -> str:
    for pattern, italian in SYNTAX_ERRORS:
        if match := re.fullmatch(pattern, message, flags=re.DOTALL):
            return match.expand(italian)
    return f"Dettaglio tecnico: {message}"


def main(args: list[str] | None = None) -> int:
    # La console di Windows non sa stampare tutti i caratteri dei nomi di file.
    for stream in (sys.stdout, sys.stderr):
        stream.reconfigure(errors="replace")
    try:
        return app(args=args, prog_name="mdma", standalone_mode=False) or 0
    except typer.Abort:
        typer.echo("Conversione annullata.", err=True)
        return 130
    except Exception as error:
        # Gli errori di sintassi di typer hanno tutti format_message().
        if not hasattr(error, "format_message"):
            raise
        typer.echo("Errore: comando non valido. Scrivi «mdma --help» per l'aiuto.", err=True)
        typer.echo(_translate(error.format_message()), err=True)
        return 2


if __name__ == "__main__":
    sys.exit(main())
