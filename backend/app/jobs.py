"""Registro en memoria de trabajos de optimización ejecutados en hilos de fondo."""

from __future__ import annotations

import threading
import time
import uuid
from collections.abc import Callable
from dataclasses import dataclass, field

MAX_JOBS = 20


@dataclass
class Job:
    job_id: str
    status: str = "queued"
    done: int = 0
    total: int = 0
    message: str | None = None
    result: dict | None = None
    created: float = field(default_factory=time.time)
    cancel_event: threading.Event = field(default_factory=threading.Event)

    def to_dict(self, include_result: bool = True) -> dict:
        return {
            "job_id": self.job_id,
            "status": self.status,
            "progress": (self.done / self.total) if self.total else 0.0,
            "done": self.done,
            "total": self.total,
            "message": self.message,
            "result": self.result if include_result else None,
        }


class JobRegistry:
    def __init__(self):
        self._jobs: dict[str, Job] = {}
        self._lock = threading.Lock()

    def submit(self, fn: Callable[[Callable[[int, int], None], Callable[[], bool]], dict]) -> Job:
        job = Job(job_id=uuid.uuid4().hex[:12])
        with self._lock:
            if len(self._jobs) >= MAX_JOBS:  # descarta los más antiguos terminados
                for old in sorted(self._jobs.values(), key=lambda j: j.created):
                    if old.status in ("done", "error", "cancelled"):
                        del self._jobs[old.job_id]
                        break
            self._jobs[job.job_id] = job

        def progress(done: int, total: int):
            job.done, job.total = done, total

        def worker():
            job.status = "running"
            try:
                job.result = fn(progress, job.cancel_event.is_set)
                job.status = "cancelled" if job.cancel_event.is_set() else "done"
            except Exception as e:  # se reporta al cliente
                job.status, job.message = "error", str(e)

        threading.Thread(target=worker, daemon=True, name=f"optimize-{job.job_id}").start()
        return job

    def get(self, job_id: str) -> Job | None:
        return self._jobs.get(job_id)

    def cancel(self, job_id: str) -> Job | None:
        job = self._jobs.get(job_id)
        if job:
            job.cancel_event.set()
        return job


registry = JobRegistry()
