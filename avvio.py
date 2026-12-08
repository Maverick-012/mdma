"""Prepara MDMA (la prima volta e dopo gli aggiornamenti) e lo apre nel browser.

Lo chiamano avvia.bat, avvia.command e avvia.sh. Usa solo la libreria standard e niente
sintassi recente: anche un Python vecchio deve arrivare a dire che va aggiornato.
"""

import hashlib
import os
import shutil
import subprocess
import sys
import time
from pathlib import Path

MINIMUM = (3, 11)
STAMP = "mdma-installato.txt"
# Niente messaggi di pip che confonderebbero chi non è tecnico.
PIP_OPTIONS = ["--quiet", "--disable-pip-version-check"]
# YouTube cambia spesso: ogni tanto si aggiorna la libreria che lo legge.
UPDATE_AFTER = 14 * 24 * 3600
# Codice di uscita di mdma.check quando il motore OCR non c'è.
NO_OCR = 3
MISSING_LANGUAGE = 4
REFUSED = "mdma-senza-tesseract.txt"


def run(arguments, **kwargs):
    return subprocess.call([str(argument) for argument in arguments], **kwargs)


def check_version(version):
    if tuple(version[:2]) < MINIMUM:
        raise SystemExit(
            "Serve Python 3.11 o più recente, qui c'è la versione {}.{}.\n"
            "Scaricalo da https://www.python.org/downloads/ e riprova.".format(*version[:2])
        )


def venv_python(environment):
    if os.name == "nt":
        return environment / "Scripts" / "python.exe"
    return environment / "bin" / "python"


def _fingerprint(project):
    data = (project / "pyproject.toml").read_bytes() + sys.version.encode()
    return hashlib.sha256(data + str(project).encode()).hexdigest()


def register_sources(project):
    """Windows, cartelle con accenti: Python 3.11 e 3.12 leggono male il percorso scritto da pip."""
    source = project / "src"
    site = project / ".venv" / "Lib" / "site-packages"
    if os.name == "nt" and not str(source).isascii() and site.is_dir():
        # «mbcs» è la codifica di Windows con cui quelle versioni leggono il file.
        (site / "mdma_percorso.pth").write_text(str(source) + "\n", encoding="mbcs")


def prepare(project):
    """Restituisce il Python dell'ambiente di MDMA, pronto all'uso."""
    environment = project / ".venv"
    python = venv_python(environment)
    if python.exists() and run([python, "-c", ""]):
        # Per esempio dopo aver aggiornato o rimosso Python.
        print("L'ambiente di MDMA non funziona più: lo ricreo.")
        shutil.rmtree(environment, ignore_errors=True)
    if not python.exists():
        print("Prima esecuzione: preparo MDMA. Servono la connessione e qualche minuto.")
        if run([sys.executable, "-m", "venv", environment]):
            raise SystemExit(
                "Non riesco a creare l'ambiente di Python.\n"
                "Su Ubuntu e Debian installa prima: sudo apt install python3-venv"
            )

    stamp = environment / STAMP
    fingerprint = _fingerprint(project)
    if not stamp.exists() or stamp.read_text(encoding="utf-8") != fingerprint:
        print("Installo i componenti necessari...")
        if run([python, "-m", "pip", "--version"], stdout=subprocess.DEVNULL):
            run([python, "-m", "ensurepip", "--upgrade"])
        if run([python, "-m", "pip", "install"] + PIP_OPTIONS + ["-e", project]):
            raise SystemExit(
                "Non riesco a installare i componenti. Controlla la connessione a internet "
                "e riprova."
            )
        register_sources(project)
        stamp.parent.mkdir(parents=True, exist_ok=True)
        stamp.write_text(fingerprint, encoding="utf-8")
    elif time.time() - stamp.stat().st_mtime > UPDATE_AFTER:
        print("Aggiorno il lettore di YouTube...")
        # Se non c'è rete si va avanti con la versione che c'è.
        run([python, "-m", "pip", "install"] + PIP_OPTIONS + ["--upgrade", "yt-dlp"])
        os.utime(stamp)
    return python


def offer_tesseract(project, status):
    """Su Windows, se Tesseract manca, propone di installarlo. Dopo un «no» non insiste."""
    refused = project / ".venv" / REFUSED
    if (
        status != NO_OCR
        or sys.platform != "win32"
        or not shutil.which("winget")
        or not sys.stdin.isatty()
        or refused.exists()
    ):
        return
    print(
        "\nPosso installare Tesseract adesso. Si apre la sua finestra: nella schermata dei\n"
        'componenti apri "Additional language data" e spunta Italian, French e German.'
    )
    try:
        answer = input("Vuoi installarlo ora? [s/N] ")
    except (EOFError, KeyboardInterrupt):
        return
    if answer.strip().lower() not in ("s", "si", "sì"):
        refused.write_text("", encoding="utf-8")
        print("Va bene, non te lo chiedo più. Le istruzioni sono nel file README.md.")
        return
    command = ["winget", "install", "-i", "UB-Mannheim.TesseractOCR", "--source", "winget"]
    if run(command):
        print("Installazione non riuscita o annullata. MDMA parte comunque.")
        return
    run([venv_python(project / ".venv"), "-m", "mdma.check"])


def main(arguments):
    check_version(sys.version_info)
    project = Path(__file__).resolve().parent
    # Il codice si trova anche se il percorso registrato da pip non funziona.
    previous = os.environ.get("PYTHONPATH")
    os.environ["PYTHONPATH"] = os.pathsep.join(filter(None, [str(project / "src"), previous]))
    python = prepare(project)
    status = run([python, "-m", "mdma.check"])
    if "--solo-prepara" in arguments:
        return 0 if status in (0, NO_OCR, MISSING_LANGUAGE) else 1
    offer_tesseract(project, status)
    try:
        return run([python, "-m", "mdma.web.server"] + arguments)
    except KeyboardInterrupt:
        return 0


if __name__ == "__main__":
    for stream in (sys.stdout, sys.stderr):
        if hasattr(stream, "reconfigure"):
            stream.reconfigure(errors="replace", line_buffering=True)
    sys.exit(main(sys.argv[1:]))
