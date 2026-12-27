"""Single-process bounded registry with cooperative cancellation and private results."""
from __future__ import annotations

from concurrent.futures import ThreadPoolExecutor
from dataclasses import dataclass, field
import json
from pathlib import Path
import secrets
import shutil
from tempfile import TemporaryDirectory
from threading import Event, RLock
from time import monotonic

from .contracts import Error, Expression, JobView, Problem, Result, Task
from .media import FILES, artifact_path, describe
from .services import resolve
from .worker import Worker

TTL = 15*60
MAX_ACTIVE = 4
MAX_RECORDS = 12
ACTIVE = {"queued", "running", "cancelling"}


@dataclass
class Entry:
    task: Task
    view: JobView
    result: Result | None = None
    stop: Event = field(default_factory=Event)
    expires: float = float("inf")
    readers: int = 0


class Jobs:
    def __init__(self, worker: Worker | None):
        self.worker = worker
        self.storage = TemporaryDirectory(prefix="sceneseek-private-")
        self.root = Path(self.storage.name).resolve()
        self.pool = ThreadPoolExecutor(max_workers=1, thread_name_prefix="sceneseek")
        self.lock = RLock()
        self.jobs: dict[str, Entry] = {}
        self.pending: set[Path] = set()

    def close(self):
        with self.lock:
            for job in self.jobs.values():
                job.stop.set()
        self.pool.shutdown(wait=True, cancel_futures=True)
        self.storage.cleanup()

    def purge(self):
        with self.lock:
            for key, job in list(self.jobs.items()):
                if not job.readers and monotonic() >= job.expires:
                    shutil.rmtree(job.task.folder, ignore_errors=True)
                    del self.jobs[key]

    def reserve(self, operation, detector, expression: Expression) -> Task:
        with self.lock:
            self.purge()
            active = sum(j.view.status in ACTIVE for j in self.jobs.values())
            if (active + len(self.pending) >= MAX_ACTIVE or
                    len(self.jobs)+len(self.pending) >= MAX_RECORDS):
                raise Problem(429, "queue_full", "Queue or retention limit reached. Retry later.")
            folder = self.root / secrets.token_hex(16)
            folder.mkdir(mode=0o700)
            self.pending.add(folder)
            return Task(operation, detector, expression, folder)

    def discard(self, task: Task):
        with self.lock:
            if task.folder in self.pending:
                self.pending.remove(task.folder)
                shutil.rmtree(task.folder, ignore_errors=True)

    def submit(self, task: Task) -> JobView:
        refusal = resolve(task)
        if not refusal and self.worker is None:
            raise Problem(503, "worker_unavailable", "No inference worker is configured.")
        with self.lock:
            view = JobView(id=task.folder.name, operation=task.operation, status="queued", progress=0)
            entry = Entry(task, view)
            self.pending.remove(task.folder)
            self.jobs[view.id] = entry
            self.pool.submit(self._execute, entry, refusal)
            return view.model_copy()

    def publish_import(self, task: Task, result: Result) -> JobView:
        """Register verified files without ever scheduling local inference."""
        with self.lock:
            view = JobView(id=task.folder.name, operation=task.operation, status="completed", progress=100)
            self.pending.remove(task.folder)
            self.jobs[view.id] = Entry(task, view, result=result, expires=monotonic()+TTL)
            return view.model_copy()

    def _execute(self, entry: Entry, refusal: Result | None):
        task, view = entry.task, entry.view

        def progress(value: int):
            with self.lock:
                if not entry.stop.is_set():
                    view.progress = max(view.progress, min(99, int(value)))

        with self.lock:
            if entry.stop.is_set():
                return
            view.status = "running"
            progress(1)
        result, error = None, None
        try:
            result = refusal or self.worker.execute(task, progress, entry.stop)
            if not entry.stop.is_set():
                kinds = {"segmented":("mask","overlay","cutout"), "completed":("tracking",),
                         "completed_with_gaps":("tracking",), "initial_target_missing":("tracking",)}
                result.artifacts = [describe(task, k) for k in kinds.get(result.outcome, ())]
                json.dumps(result.model_dump(), allow_nan=False)
                keep = {FILES[a.kind] for a in result.artifacts}
                for path in task.folder.iterdir():
                    if path.name not in keep:
                        if path.is_dir() and not path.is_symlink():
                            shutil.rmtree(path)
                        else:
                            path.unlink(missing_ok=True)
        except TimeoutError:
            error = Error(code="worker_timeout", message="The worker exceeded its time limit.")
        except Exception:
            error = Error(code="inference_failed", message="Inference or output validation failed.")
        finally:
            with self.lock:
                cancelled = entry.stop.is_set()
                if cancelled or error:
                    view.status = "cancelled" if cancelled else "failed"
                    view.error = None if cancelled else error
                    shutil.rmtree(task.folder, ignore_errors=True)
                else:
                    entry.result = result
                    view.status, view.progress = "completed", 100
                entry.expires = monotonic()+TTL

    def _find(self, key: str) -> Entry:
        self.purge()
        if key not in self.jobs:
            raise Problem(404, "job_missing", "Unknown or expired job.")
        return self.jobs[key]

    def status(self, key: str) -> JobView:
        with self.lock:
            return self._find(key).view.model_copy()

    def cancel(self, key: str) -> JobView:
        with self.lock:
            job = self._find(key)
            if job.view.status == "queued":
                job.stop.set()
                job.view.status = "cancelled"
                job.expires = monotonic()+TTL
                shutil.rmtree(job.task.folder, ignore_errors=True)
            elif job.view.status == "running":
                job.stop.set()
                job.view.status = "cancelling"
            return job.view.model_copy()

    def result(self, key: str) -> Result:
        with self.lock:
            job = self._find(key)
            if job.result is None:
                raise Problem(409, "no_result", "Check job status. No completed result is available.")
            return job.result

    def acquire(self, key: str, artifact_id: str):
        with self.lock:
            entry = self._find(key)
            for asset in self.result(key).artifacts:
                if asset.id == artifact_id:
                    path = artifact_path(entry.task, asset.kind)
                    if path.stat().st_size != asset.size:
                        break
                    file = path.open("rb")
                    entry.readers += 1
                    return entry, asset, file
            raise Problem(404, "artifact_missing", "Artifact unavailable.")

    def release(self, entry, file):
        with self.lock:
            file.close()
            entry.readers -= 1
