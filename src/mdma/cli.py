"""Ingresso da riga di comando."""

import sys
from pathlib import Path
from typing import Annotated

import typer

from mdma.core.convert import convert_file
from mdma.core.errors import DestinationExistsError, MdmaError

# typer genera aiuto ed errori di sintassi in inglese: li sostituiamo con i nostri.
HELP = """Uso: mdma FILE [OPZIONI]

Converte un documento in un file Markdown (.md).

Opzioni:
  -o, --cartella CARTELLA  dove salvare il .md (predefinito: accanto all'originale)
  --sovrascrivi            sostituisce il .md se esiste già
  --help                   mostra questo aiuto
"""

app = typer.Typer(add_completion=False)


def _show_help(requested: bool) -> None:
    if requested:
        typer.echo(HELP, nl=False)
        raise typer.Exit()


@app.command(add_help_option=False)
def convert(
    file: Path,
    folder: Annotated[Path | None, typer.Option("--cartella", "-o")] = None,
    overwrite: Annotated[bool, typer.Option("--sovrascrivi")] = False,
    show_help: Annotated[bool, typer.Option("--help", callback=_show_help, is_eager=True)] = False,
) -> None:
    try:
        destination = convert_file(file, output_dir=folder, overwrite=overwrite, on_warning=_warn)
    except DestinationExistsError as error:
        _fail(f"{error} Per sostituirlo aggiungi --sovrascrivi.")
    except MdmaError as error:
        _fail(str(error))
    except Exception as error:
        _fail(f"Errore imprevisto durante la conversione ({type(error).__name__}: {error}).")
    typer.echo(f"Fatto: {destination}")


def _warn(message: str) -> None:
    typer.echo(f"Avviso: {message}", err=True)


def _fail(message: str) -> None:
    typer.echo(f"Errore: {message}", err=True)
    raise typer.Exit(1)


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
        typer.echo(f"Dettaglio tecnico: {error.format_message()}", err=True)
        return 2


if __name__ == "__main__":
    sys.exit(main())
