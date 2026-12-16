"""Server locale: espone il nucleo alla pagina del browser, solo su 127.0.0.1."""

import argparse
import socket
import tempfile
import webbrowser
import zipfile
from contextlib import asynccontextmanager
from pathlib import Path

import uvicorn
from fastapi import FastAPI, HTTPException, Query, Request
from fastapi.responses import FileResponse, JSONResponse, Response
from fastapi.staticfiles import StaticFiles
from starlette.background import BackgroundTask

from mdma.core.converters import CONVERTERS
from mdma.core.converters.youtube import link_problem, video_url
from mdma.core.errors import InvalidOptionError
from mdma.core.options import OCR_MODES, Options, parse_languages, parse_tokens
from mdma.web.jobs import Job, JobManager

HOST = "127.0.0.1"
DEFAULT_PORT = 8765
STATIC = Path(__file__).parent / "static"
PREVIEW_CHARS = 100_000
LOCAL_NAMES = ("127.0.0.1", "localhost")


def create_app(manager: JobManager) -> FastAPI:
    @asynccontextmanager
    async def lifespan(app):
        yield
        manager.close()

    app = FastAPI(lifespan=lifespan, docs_url=None, redoc_url=None, openapi_url=None)

    @app.middleware("http")
    async def only_this_page(request: Request, call_next):
        # Ascoltare su 127.0.0.1 non basta: un sito aperto nel browser può mandare richieste
        # a questo indirizzo. Si controllano il nome richiesto, l'origine e, per le modifiche,
        # un'intestazione che un altro sito non può aggiungere senza permesso.
        host = request.headers.get("host", "")
        origin = request.headers.get("origin")
        if (
            host.split(":")[0] not in LOCAL_NAMES
            or (origin is not None and origin != f"http://{host}")
            or (request.method not in ("GET", "HEAD") and request.headers.get("x-mdma") != "1")
        ):
            return JSONResponse({"detail": "Richiesta rifiutata."}, status_code=403)
        response = await call_next(request)
        response.headers["Content-Security-Policy"] = "default-src 'self'"
        response.headers["X-Content-Type-Options"] = "nosniff"
        response.headers["Cache-Control"] = "no-store"
        return response

    def find(job_id: str) -> Job:
        job = manager.get(job_id)
        if job is None:
            raise HTTPException(404, "Questa conversione non esiste più: ricarica il file.")
        return job

    def find_done(job_id: str) -> Job:
        job = find(job_id)
        if job.state != "done":
            raise HTTPException(409, "Il risultato non è disponibile.")
        return job

    @app.get("/")
    def index():
        return FileResponse(STATIC / "index.html")

    @app.get("/favicon.ico")
    def favicon():
        # Il browser la chiede da solo: rispondere «niente» evita un errore in console.
        return Response(status_code=204)

    @app.get("/api/formats")
    def formats():
        return {"extensions": sorted(e for c in CONVERTERS for e in c.extensions)}

    def read_options(
        language: str, ocr: str, pages: str, split: bool, tokens: str, images: bool = True
    ) -> Options:
        try:
            languages = parse_languages(language)
            max_tokens = parse_tokens(tokens or None)
        except InvalidOptionError as error:
            raise HTTPException(422, str(error)) from error
        if ocr not in OCR_MODES:
            raise HTTPException(422, f"Opzione OCR «{ocr}» non valida.")
        return Options(
            languages=languages,
            ocr=ocr,
            pages=pages.strip() or None,
            split=split,
            max_tokens=max_tokens,
            images=images,
        )

    @app.post("/api/youtube", status_code=201)
    def create_link_job(
        url: str,
        language: str = "auto",
        ocr: str = "auto",
        pages: str = "",
        split: bool = False,
        tokens: str = "",
    ):
        clean = video_url(url)
        if clean is None:
            raise HTTPException(422, link_problem(url))
        job = manager.new_link_job(clean, read_options(language, ocr, pages, split, tokens))
        manager.start(job)
        return job.public()

    @app.post("/api/jobs", status_code=201)
    async def create_job(
        name: str,
        request: Request,
        language: str = "auto",
        ocr: str = "auto",
        pages: str = "",
        split: bool = False,
        tokens: str = "",
        images: bool = True,
    ):
        options = read_options(language, ocr, pages, split, tokens, images)
        job = manager.new_job(name, options)
        try:
            # Il corpo della richiesta è il file: arriva e si scrive a blocchi.
            with open(job.input_path, "wb") as output:
                async for chunk in request.stream():
                    output.write(chunk)
        except OSError as error:
            manager.discard(job)
            raise HTTPException(
                507, "Non riesco a salvare il file: controlla lo spazio libero su disco."
            ) from error
        except BaseException:
            manager.discard(job)
            raise
        manager.start(job)
        return job.public()

    @app.get("/api/jobs/{job_id}")
    def job_status(job_id: str):
        return find(job_id).public()

    @app.post("/api/jobs/{job_id}/cancel")
    def cancel_job(job_id: str):
        job = find(job_id)
        manager.cancel(job)
        return job.public()

    @app.get("/api/jobs/{job_id}/preview")
    def preview(job_id: str):
        with open(find_done(job_id).preview_path, encoding="utf-8") as stream:
            text = stream.read(PREVIEW_CHARS)
            truncated = bool(stream.read(1))
        return {"text": text, "truncated": truncated}

    def zipped(jobs: list[Job], filename: str) -> FileResponse:
        handle, name = tempfile.mkstemp(dir=manager.workdir, suffix=".zip")
        used: set[str] = set()
        with open(handle, "wb") as output, zipfile.ZipFile(output, "w", zipfile.ZIP_DEFLATED) as z:
            for job in jobs:
                folders: dict[str, str] = {}
                # Con più file insieme i nomi possono ripetersi: il .md rinominato non
                # troverebbe più la sua cartella di immagini, quindi stanno insieme.
                nested = None
                if len(jobs) > 1 and job.has_sibling_images:
                    nested = _unique(Path(job.output).stem, used)
                for path, inside in job.files:
                    if nested:
                        z.write(path, f"{nested}/{inside}")
                        continue
                    folder, slash, rest = inside.partition("/")
                    if slash:
                        if folder not in folders:
                            folders[folder] = _unique(folder, used)
                        z.write(path, f"{folders[folder]}/{rest}")
                    else:
                        z.write(path, _unique(inside, used))
        return FileResponse(
            name,
            filename=filename,
            media_type="application/zip",
            background=BackgroundTask(Path(name).unlink, missing_ok=True),
        )

    @app.get("/api/jobs/{job_id}/download")
    def download(job_id: str):
        job = find_done(job_id)
        if job.output.endswith(".zip"):
            return zipped([job], job.output)
        return FileResponse(job.results[0][0], filename=job.output, media_type="text/markdown")

    @app.get("/api/download.zip")
    def download_zip(job_ids: list[str] = Query(alias="id")):  # noqa: B008
        return zipped([find_done(job_id) for job_id in job_ids], "markdown.zip")

    app.mount("/static", StaticFiles(directory=STATIC), name="static")
    return app


def _unique(name: str, used: set[str]) -> str:
    candidate, number = name, 1
    while candidate.lower() in used:
        number += 1
        candidate = f"{Path(name).stem} ({number}){Path(name).suffix}"
    used.add(candidate.lower())
    return candidate


def _listen(port: int) -> socket.socket:
    """La porta richiesta, oppure una libera qualsiasi se è occupata."""
    for candidate in (port, 0):
        listener = socket.socket(socket.AF_INET, socket.SOCK_STREAM)
        try:
            listener.bind((HOST, candidate))
        except OSError:
            listener.close()
            continue
        listener.listen()
        return listener
    raise SystemExit("Errore: non riesco ad aprire nessuna porta su questo computer.")


def main(args: list[str] | None = None) -> None:
    parser = argparse.ArgumentParser(
        prog="mdma-web", description="Apre MDMA nel browser.", add_help=False
    )
    parser.add_argument("--porta", type=int, default=DEFAULT_PORT, help="porta da usare")
    parser.add_argument("--senza-browser", action="store_true", help="non apre il browser")
    parser.add_argument("--help", action="help", help="mostra questo aiuto")
    parser._optionals.title = "opzioni"
    options = parser.parse_args(args)

    listener = _listen(options.porta)
    url = f"http://{HOST}:{listener.getsockname()[1]}/"
    print(f"MDMA è pronto: {url}\nPer chiuderlo premi Ctrl+C in questa finestra.", flush=True)
    if not options.senza_browser:
        webbrowser.open(url)
    config = uvicorn.Config(create_app(JobManager()), log_level="warning")
    try:
        uvicorn.Server(config).run(sockets=[listener])
    except KeyboardInterrupt:
        pass


if __name__ == "__main__":
    main()
