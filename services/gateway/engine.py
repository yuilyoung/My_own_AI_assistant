import asyncio
import time
from collections.abc import AsyncIterator
from contextlib import aclosing
from dataclasses import dataclass, field
from uuid import uuid4

from .contracts import TEEN_VOICES, Reply, Segment, Voice
from .policy import system_prompt
from .providers import LLM, TTS, validate_wav
from .store import Store


@dataclass
class Turn:
    id: str
    session_id: str
    generation: int
    text: str
    voice: Voice = "seorin"
    status: str = "thinking"
    segments: list = field(default_factory=list)
    warning: str | None = None
    error: str | None = None
    created: float = field(default_factory=time.monotonic)
    task: asyncio.Task | None = None
    timing_ms: dict[str, int | None] | None = None

    def view(self) -> dict:
        return {
            "id": self.id,
            "session_id": self.session_id,
            "generation": self.generation,
            "status": self.status,
            "segments": list(self.segments),
            "warning": self.warning,
            "error": self.error,
            "timing_ms": dict(self.timing_ms) if self.timing_ms is not None else None,
        }


class Engine:
    def __init__(self, store: Store, llm: LLM, tts: TTS, timeout: float = 90):
        self.store, self.llm, self.tts, self.timeout = store, llm, tts, timeout
        self.turns: dict[str, Turn] = {}
        self.current: dict[str, str] = {}
        self.generations: dict[str, int] = {}
        self.audio: dict[str, tuple[str, str, float, bytes]] = {}
        self.tasks: set[asyncio.Task] = set()
        self.inference = asyncio.Semaphore(1)

    def _prune(self):
        now = time.monotonic()
        for aid, (_, _, created, _) in list(self.audio.items()):
            if now - created > 300:
                del self.audio[aid]
        completed = [
            t for t in self.turns.values() if t.status in {"completed", "cancelled", "error"}
        ]
        for t in sorted(completed, key=lambda t: t.created)[:-50]:
            self.turns.pop(t.id, None)
            if self.current.get(t.session_id) == t.id:
                self.current.pop(t.session_id, None)

    def start(self, sid: str, text: str, voice: Voice = "seorin") -> dict:
        session = self.store.session(sid)
        if session["mode"] == "companion" and voice in TEEN_VOICES:
            raise ValueError("This character is available only in assistant mode")
        active_others = sum(
            t.status in {"thinking", "synthesizing"}
            for t in self.turns.values()
            if t.session_id != sid
        )
        if active_others >= 4:
            raise ValueError("Too many active turns")
        self._prune()
        if sid in self.current:
            self.cancel(sid, self.current[sid])
        gen = self.generations.get(sid, 0) + 1
        self.generations[sid] = gen
        t = Turn(str(uuid4()), sid, gen, text, voice)
        self.turns[t.id] = t
        self.current[sid] = t.id
        t.task = asyncio.create_task(self._run(t))
        self.tasks.add(t.task)
        t.task.add_done_callback(lambda task: self._task_done(t, task))
        return t.view()

    def _task_done(self, t: Turn, task: asyncio.Task):
        self.tasks.discard(task)
        # A task cancelled before its coroutine starts never enters _run.
        if task.cancelled():
            self._discard_cancelled_turn(t)

    def _active(self, t: Turn):
        return self.current.get(t.session_id) == t.id and t.status not in {"cancelled", "error"}

    async def _reply_segments(self, prompt: list[dict]) -> AsyncIterator[Segment]:
        stream_reply = getattr(self.llm, "stream_segments", None)
        if stream_reply is None:
            reply = Reply.model_validate(
                await asyncio.wait_for(self.llm.reply(prompt), self.timeout)
            )
            for segment in reply.segments:
                yield segment
            return

        async with aclosing(stream_reply(prompt)) as stream:
            while True:
                try:
                    async with asyncio.timeout(self.timeout):
                        segment = await anext(stream)
                except StopAsyncIteration:
                    break
                yield Segment.model_validate(segment)

    async def _buffered_reply_segments(self, prompt: list[dict]) -> AsyncIterator[Segment]:
        # Keep reading the local LLM while TTS works, without unbounded buffering.
        queue: asyncio.Queue[Segment | BaseException | None] = asyncio.Queue(maxsize=1)
        closing = False

        async def produce():
            try:
                async with aclosing(self._reply_segments(prompt)) as stream:
                    async for segment in stream:
                        # A provider may swallow cancellation and return a late reply.
                        # The consumer has exited; never wait on its abandoned queue.
                        if closing:
                            return
                        await queue.put(segment)
            except asyncio.CancelledError as exc:
                if closing:
                    raise
                await queue.put(exc)
            except Exception as exc:
                if not closing:
                    await queue.put(exc)
            else:
                if not closing:
                    await queue.put(None)

        producer = asyncio.create_task(produce())
        try:
            while True:
                item = await queue.get()
                if item is None:
                    return
                if isinstance(item, BaseException):
                    raise item
                yield item
        finally:
            closing = True
            producer.cancel()
            await asyncio.gather(producer, return_exceptions=True)

    async def _run(self, t: Turn):
        try:
            s = self.store.session(t.session_id)
            prompt = [
                {
                    "role": "system",
                    "content": system_prompt(s["mode"], self.store.memories(s["id"]), t.voice),
                }
            ]
            prompt += self.store.history(s["id"])
            prompt += [{"role": "user", "content": t.text}]
            async with self.inference:
                if not self._active(t):
                    return
                inference_started = time.monotonic()
                timing: dict[str, int | None] = {
                    "queue": round((inference_started - t.created) * 1000),
                    "first_segment": None,
                    "first_audio_ready": None,
                    "first_audio_synthesis": None,
                }
                segments: list[Segment] = []
                async with aclosing(self._buffered_reply_segments(prompt)) as stream:
                    async for segment in stream:
                        if not self._active(t):
                            return
                        if timing["first_segment"] is None:
                            timing["first_segment"] = round(
                                (time.monotonic() - inference_started) * 1000
                            )
                        t.status = "synthesizing"
                        segments.append(segment)
                        audio_id = None
                        try:
                            synthesis_started = time.monotonic()
                            # Older single-voice workers accept only the segment text.
                            speak = getattr(self.tts, "synthesize_voice", None)
                            audio = (
                                speak(segment.text, t.voice)
                                if speak
                                else self.tts.synthesize(segment.text)
                            )
                            wav = await asyncio.wait_for(audio, self.timeout)
                            if not self._active(t):
                                return
                            if wav:
                                validate_wav(wav)
                                audio_id = str(uuid4())
                                # Bound all in-memory audio, evict oldest; never persist recordings.
                                while (
                                    self.audio
                                    and sum(len(a[3]) for a in self.audio.values()) + len(wav)
                                    > 32_000_000
                                ):
                                    self.audio.pop(next(iter(self.audio)))
                                ready = time.monotonic()
                                self.audio[audio_id] = (t.session_id, t.id, ready, wav)
                                if timing["first_audio_ready"] is None:
                                    timing["first_audio_ready"] = round(
                                        (ready - inference_started) * 1000
                                    )
                                    timing["first_audio_synthesis"] = round(
                                        (ready - synthesis_started) * 1000
                                    )
                        except asyncio.CancelledError:
                            raise
                        except Exception:
                            t.warning = "TTS_UNAVAILABLE"
                        if not self._active(t):
                            return
                        t.segments.append({**segment.model_dump(), "audio_id": audio_id})
                if self._active(t):
                    reply = Reply(segments=segments)
                    self.store.save_exchange(t.session_id, t.id, t.text, reply.model_dump())
                    t.timing_ms = timing
                    t.status = "completed"
        except asyncio.CancelledError:
            self._discard_cancelled_turn(t)
        except Exception:
            if self._active(t):
                self._discard_output(t)
                t.warning = None
                t.status = "error"
                t.error = "LLM_UNAVAILABLE_OR_INVALID_REPLY"

    def snapshot(self, sid: str, tid: str) -> dict:
        t = self.turns.get(tid)
        if t is None or t.session_id != sid:
            raise KeyError(tid)
        return t.view()

    def _discard_output(self, t: Turn):
        t.timing_ms = None
        t.segments.clear()
        for aid, (owner, turn, _, _) in list(self.audio.items()):
            if owner == t.session_id and turn == t.id:
                del self.audio[aid]

    def _discard_cancelled_turn(self, t: Turn):
        t.status = "cancelled"
        self._discard_output(t)
        if self.current.get(t.session_id) == t.id:
            self.current.pop(t.session_id)

    def cancel(self, sid: str, tid: str):
        self.snapshot(sid, tid)
        t = self.turns[tid]
        self._discard_cancelled_turn(t)
        # Repeated DELETEs must not interrupt the first cancellation's provider cleanup.
        if t.task and not t.task.done() and not t.task.cancelling():
            t.task.cancel()

    def get_audio(self, sid: str, aid: str) -> bytes:
        self._prune()
        record = self.audio.get(aid)
        if record is None or record[0] != sid:
            raise KeyError(aid)
        return record[3]

    async def close(self):
        tasks = list(self.tasks)
        for task in tasks:
            if not task.cancelling():
                task.cancel()
        if tasks:
            await asyncio.gather(*tasks, return_exceptions=True)
        self.audio.clear()
