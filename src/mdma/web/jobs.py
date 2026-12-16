"""Conversioni in background: un processo per file, così si possono annullare davvero."""

import multiprocessing
import os
import shutil
import tempfile
import threading
import time
import uuid
from collections.abc import Callable
from dataclasses import dataclass, field
from pathlib import Path

from mdma.core.assets import images_folder
from mdma.core.convert import convert_file
from mdma.core.errors import MdmaError
from mdma.core.names import safe_name
from mdma.core.options import Options
from mdma.core.split import INDEX

WORKDIR_PREFIX = "mdma-web-"
HEARTBEAT_SECONDS = 60
STALE_SECONDS = 10 * HEARTBEAT_SECONDS
FINISHED = ("done", "error", "cancelled")


def remove_stale_workdirs(parent: Path) -> None:
    """Cancella i file rimasti da un programma chiuso di forza."""
    for folder in parent.glob(f"{WORKDIR_PREFIX}*"):
        try:
            if time.time() - folder.stat().st_mtime > STALE_SECONDS:
                shutil.rmtree(folder, ignore_errors=True)
        except OSError:
            continue


def convert_worker(path: Path | str, output_dir: Path, pipe, options: Options) -> None:
    """Gira nel processo figlio e racconta al padre cosa succede."""
    try:
        result = convert_file(
            path,
            output_dir=output_dir,
            options=options,
            on_warning=lambda text: pipe.send(("warning", text)),
            on_progress=lambda done, total: pipe.send(("progress", done, total)),
        )
        # Una cartella di capitoli, o un file con le sue immagini, si scarica compressa.
        if result.is_dir():
            name = f"{result.name}.zip"
        elif images_folder(result).is_dir():
            name = f"{result.stem}.zip"
        else:
            name = result.name
        pipe.send(("done", name))
    except MdmaError as error:
        pipe.send(("error", str(error)))
    except Exception as error:
        pipe.send(("error", f"Errore imprevisto ({type(error).__name__}: {error})."))


@dataclass
class Job:
    id: str
    name: str
    folder: Path
    options: Options = field(default_factory=Options)
    url: str | None = None
    state: str = "queued"
    done: int = 0
    total: int | None = None
    output: str | None = None
    error: str | None = None
    warnings: list[str] = field(default_factory=list)
    process: multiprocessing.process.BaseProcess | None = None
    thread: threading.Thread | None = None

    @property
    def input_path(self) -> Path:
        return self.folder / "ingresso" / self.name

    @property
    def results(self) -> list[tuple[Path, str]]:
        """I file prodotti, con il nome che avranno dentro uno ZIP."""
        output = self.folder / "uscita"
        return [
            (path, path.relative_to(output).as_posix()) for path in sorted(output.rglob("*.md"))
        ]

    @property
    def files(self) -> list[tuple[Path, str]]:
        """Tutti i file prodotti (anche le immagini), con il nome che avranno nello ZIP."""
        output = self.folder / "uscita"
        return [
            (path, path.relative_to(output).as_posix())
            for path in sorted(output.rglob("*"))
            if path.is_file()
        ]

    @property
    def has_sibling_images(self) -> bool:
        return any(
            "/" in inside and inside.split("/")[0].endswith("_immagini") for _, inside in self.files
        )

    @property
    def preview_path(self) -> Path:
        files = self.results
        return next((path for path, _ in files if path.name == INDEX), files[0][0])

    def public(self) -> dict:
        keys = ("id", "name", "state", "done", "total", "output", "error", "warnings")
        return {key: getattr(self, key) for key in keys}


class JobManager:
    def __init__(
        self,
        workdir: Path | None = None,
        worker: Callable = convert_worker,
        parallel: int = 2,
    ) -> None:
        if workdir is None:
            remove_stale_workdirs(Path(tempfile.gettempdir()))
            workdir = Path(tempfile.mkdtemp(prefix=WORKDIR_PREFIX))
        workdir.mkdir(parents=True, exist_ok=True)
        self.workdir = workdir
        self._worker = worker
        self._context = multiprocessing.get_context("spawn")
        self._slots = threading.Semaphore(parallel)
        self._lock = threading.Lock()
        self._jobs: dict[str, Job] = {}
        self._closed = threading.Event()
        threading.Thread(target=self._heartbeat, daemon=True).start()

    def _heartbeat(self) -> None:
        while not self._closed.wait(HEARTBEAT_SECONDS):
            try:
                os.utime(self.workdir)
            except OSError:
                return

    def new_job(self, name: str, options: Options | None = None) -> Job:
        """Prepara le cartelle. Il chiamante scrive in `input_path` e poi chiama `start`."""
        job_id = uuid.uuid4().hex
        job = Job(
            id=job_id,
            name=safe_name(name),
            folder=self.workdir / job_id,
            options=options or Options(),
        )
        job.input_path.parent.mkdir(parents=True)
        return job

    def new_link_job(self, url: str, options: Options | None = None) -> Job:
        job_id = uuid.uuid4().hex
        job = Job(
            id=job_id,
            name=url,
            folder=self.workdir / job_id,
            options=options or Options(),
            url=url,
        )
        job.folder.mkdir()
        return job

    def discard(self, job: Job) -> None:
        shutil.rmtree(job.folder, ignore_errors=True)

    def start(self, job: Job) -> None:
        job.thread = threading.Thread(target=self._run, args=(job,), daemon=True)
        with self._lock:
            self._jobs[job.id] = job
        job.thread.start()

    def get(self, job_id: str) -> Job | None:
        with self._lock:
            return self._jobs.get(job_id)

    def cancel(self, job: Job) -> None:
        with self._lock:
            if job.state in FINISHED:
                return
            job.state = "cancelled"
            if job.process is not None and job.process.is_alive():
                job.process.terminate()

    def join(self, job_id: str, timeout: float | None = None) -> None:
        job = self.get(job_id)
        if job is not None and job.thread is not None:
            job.thread.join(timeout)

    def close(self) -> None:
        self._closed.set()
        with self._lock:
            jobs = list(self._jobs.values())
        for job in jobs:
            self.cancel(job)
        for job in jobs:
            if job.thread is not None:
                job.thread.join(10)
        shutil.rmtree(self.workdir, ignore_errors=True)

    def _run(self, job: Job) -> None:
        state, error = "cancelled", None
        try:
            # In attesa di un posto libero, controllando se nel frattempo è stato annullato.
            while not self._slots.acquire(timeout=0.1):
                if job.state == "cancelled":
                    break
            else:
                try:
                    state, error = self._convert(job)
                finally:
                    self._slots.release()
        except Exception as failure:
            state = "error"
            error = f"Errore imprevisto ({type(failure).__name__}: {failure})."
        finally:
            # Prima si cancellano i file, poi si annuncia la fine: chi vede «pronto»
            # sa che il file caricato non c'è già più.
            shutil.rmtree(job.folder / "ingresso", ignore_errors=True)
            if state != "done" or job.state == "cancelled":
                shutil.rmtree(job.folder, ignore_errors=True)
            self._finish(job, state, error)

    def _convert(self, job: Job) -> tuple[str, str | None]:
        """Esegue il processo figlio e restituisce l'esito (stato, messaggio)."""
        receiver, sender = self._context.Pipe(duplex=False)
        with self._lock:
            if job.state == "cancelled":
                return "cancelled", None
            job.process = self._context.Process(
                target=self._worker,
                args=(job.url or job.input_path, job.folder / "uscita", sender, job.options),
                daemon=True,
            )
            job.process.start()
            job.state = "running"
        sender.close()
        outcome = "error", "La conversione si è interrotta in modo inatteso."
        try:
            while True:
                kind, *values = receiver.recv()
                if kind == "progress":
                    job.done, job.total = values
                elif kind == "warning":
                    job.warnings.append(values[0])
                elif kind == "done":
                    job.output = values[0]
                    outcome = "done", None
                elif kind == "error":
                    outcome = "error", values[0]
        except (EOFError, OSError):
            pass
        finally:
            receiver.close()
            job.process.join()
        return outcome

    def _finish(self, job: Job, state: str, error: str | None) -> None:
        with self._lock:
            if job.state not in FINISHED:
                job.error = error
                job.state = state
