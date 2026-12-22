"""Bounded, session-scoped transcription jobs, separate from persisted chat history."""

import asyncio
import time
from dataclasses import dataclass, field
from uuid import uuid4

from .contracts import TurnInput
from .speech import STT, validate_input_wav
from .store import Store


@dataclass
class Transcription:
    id: str
    session_id: str
    status: str = "queued"
    text: str | None = None
    error: str | None = None
    created: float = field(default_factory=time.monotonic)
    task: asyncio.Task | None = None
    timing_ms: dict[str, int] | None = None

    def view(self):
        return {
            "id": self.id,
            "session_id": self.session_id,
            "status": self.status,
            "text": self.text,
            "error": self.error,
            "timing_ms": dict(self.timing_ms) if self.timing_ms is not None else None,
        }


class Transcriptions:
    def __init__(self, store: Store, provider: STT | None):
        self.store, self.provider = store, provider
        self.jobs: dict[str, Transcription] = {}
        self.current: dict[str, str] = {}
        self.tasks: set[asyncio.Task] = set()
        self.inference = asyncio.Semaphore(1)

    def _prune(self):
        finished = [j for j in self.jobs.values() if j.status not in {"queued", "transcribing"}]
        ordered = sorted(finished, key=lambda j: j.created)
        for job in ordered:
            if time.monotonic() - job.created > 300 or len(self.jobs) > 50:
                self.jobs.pop(job.id, None)
                if self.current.get(job.session_id) == job.id:
                    self.current.pop(job.session_id, None)

    def start(self, sid: str, data: bytes) -> dict:
        self.store.session(sid)
        validate_input_wav(data)
        if self.provider is None:
            raise ValueError("STT disabled")
        active_others = sum(
            j.status in {"queued", "transcribing"}
            for j in self.jobs.values()
            if j.session_id != sid
        )
        if active_others >= 4:
            raise ValueError("Transcription queue full")
        self.cancel_session(sid)
        job = Transcription(str(uuid4()), sid)
        self.jobs[job.id] = job
        self.current[sid] = job.id
        job.task = asyncio.create_task(self._run(job, data))
        self.tasks.add(job.task)
        job.task.add_done_callback(lambda task: self._task_done(job, task))
        return job.view()

    def _task_done(self, job: Transcription, task: asyncio.Task):
        self.tasks.discard(task)
        # A task cancelled before its coroutine starts never enters _run.
        if task.cancelled():
            self._discard_cancelled(job)

    def _active(self, job):
        return self.current.get(job.session_id) == job.id and job.status in {
            "queued",
            "transcribing",
        }

    async def _run(self, job: Transcription, data: bytes):
        try:
            async with self.inference:
                if not self._active(job):
                    return
                job.status = "transcribing"
                inference_started = time.monotonic()
                text = await self.provider.transcribe(data)
                if self._active(job):
                    job.text = TurnInput(text=text).text
                    finished = time.monotonic()
                    job.timing_ms = {
                        "queue": round((inference_started - job.created) * 1000),
                        "inference": round((finished - inference_started) * 1000),
                    }
                    job.status = "completed"
        except asyncio.CancelledError:
            self._discard_cancelled(job)
        except Exception:
            if self._active(job):
                job.status = "error"
                job.error = "STT_UNAVAILABLE_OR_INVALID_OUTPUT"
        finally:
            data = b""

    def snapshot(self, sid: str, tid: str) -> dict:
        self._prune()
        job = self.jobs.get(tid)
        if job is None or job.session_id != sid:
            raise KeyError(tid)
        return job.view()

    def cancel(self, sid: str, tid: str):
        self.snapshot(sid, tid)
        self._cancel(self.jobs[tid])

    def _discard_cancelled(self, job: Transcription):
        job.status, job.text, job.error = "cancelled", None, None
        job.timing_ms = None
        if self.current.get(job.session_id) == job.id:
            self.current.pop(job.session_id)

    def _cancel(self, job: Transcription):
        already_cancelled = job.status == "cancelled"
        self._discard_cancelled(job)
        if job.task and not job.task.done() and not already_cancelled:
            job.task.cancel()

    def cancel_session(self, sid: str):
        self._prune()
        tid = self.current.get(sid)
        if tid is not None:
            self._cancel(self.jobs[tid])

    async def close(self):
        tasks = list(self.tasks)
        for job in list(self.jobs.values()):
            job.status, job.text = "cancelled", None
            job.timing_ms = None
        for task in tasks:
            # Do not interrupt provider cleanup already started by cancellation.
            if not task.done() and not task.cancelling():
                task.cancel()
        if tasks:
            await asyncio.gather(*tasks, return_exceptions=True)
        self.jobs.clear()
        self.current.clear()
