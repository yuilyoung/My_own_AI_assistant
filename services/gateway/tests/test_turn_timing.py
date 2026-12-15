import asyncio
from types import SimpleNamespace

import pytest
from gateway.contracts import Segment, SessionCreate
from gateway.engine import Engine
from gateway.store import Store
from gateway.tests.test_speech import wav_bytes


@pytest.mark.asyncio
async def test_turn_timing_is_scoped_and_copied(tmp_path, monkeypatch):
    clock = [100.0]
    monkeypatch.setattr("gateway.engine.time", SimpleNamespace(monotonic=lambda: clock[0]))
    entered = asyncio.Event()
    release = asyncio.Event()

    class LLM:
        async def stream_segments(self, prompt):
            clock[0] = 100.375
            yield Segment(text="안녕하세요.")

    class TTS:
        async def synthesize(self, text):
            entered.set()
            await release.wait()
            return wav_bytes()

    store = Store(tmp_path / "db.sqlite3")
    engine = Engine(store, LLM(), TTS())
    sid = store.create_session(SessionCreate(mode="assistant"))["id"]
    other = store.create_session(SessionCreate(mode="companion"))["id"]
    try:
        start = engine.start(sid, "안녕")
        turn = engine.turns[start["id"]]
        turn.created = clock[0]
        assert start["timing_ms"] is None
        clock[0] = 100.125
        await asyncio.wait_for(entered.wait(), 2)
        assert engine.snapshot(sid, turn.id)["timing_ms"] is None
        clock[0] = 100.625
        release.set()
        await asyncio.wait_for(turn.task, 2)
        done = engine.snapshot(sid, turn.id)
        assert done["status"] == "completed"
        assert done["timing_ms"] == {
            "queue": 125,
            "first_segment": 250,
            "first_audio_ready": 500,
            "first_audio_synthesis": 250,
        }
        assert engine.get_audio(sid, done["segments"][0]["audio_id"]) == wav_bytes()
        with pytest.raises(KeyError):
            engine.snapshot(other, turn.id)
        done["timing_ms"]["queue"] = 999
        assert engine.snapshot(sid, turn.id)["timing_ms"]["queue"] == 125
        assert "timing_ms" not in str(store.history(sid))
        engine.cancel(sid, turn.id)
        assert engine.snapshot(sid, turn.id)["timing_ms"] is None
    finally:
        release.set()
        await engine.close()
        store.close()


@pytest.mark.asyncio
@pytest.mark.parametrize("second_audio", [None, b"invalid WAV", wav_bytes()])
async def test_first_audio_timing_requires_valid_audio(tmp_path, monkeypatch, second_audio):
    clock = [100.0]
    monkeypatch.setattr("gateway.engine.time", SimpleNamespace(monotonic=lambda: clock[0]))

    class LLM:
        async def stream_segments(self, prompt):
            yield Segment(text="첫 번째.")
            yield Segment(text="두 번째.")

    class TTS:
        async def synthesize(self, text):
            clock[0] += 0.125
            return b"invalid WAV" if text == "첫 번째." else second_audio

    store = Store(tmp_path / "db.sqlite3")
    engine = Engine(store, LLM(), TTS())
    sid = store.create_session(SessionCreate(mode="assistant"))["id"]
    try:
        start = engine.start(sid, "안녕")
        turn = engine.turns[start["id"]]
        turn.created = clock[0]
        await asyncio.wait_for(turn.task, 2)
        done = engine.snapshot(sid, turn.id)
        assert done["status"] == "completed"
        assert done["segments"][0]["audio_id"] is None
        valid = second_audio == wav_bytes()
        assert done["timing_ms"] == {
            "queue": 0,
            "first_segment": 0,
            "first_audio_ready": 250 if valid else None,
            "first_audio_synthesis": 125 if valid else None,
        }
        assert (done["segments"][1]["audio_id"] is not None) == valid
    finally:
        await engine.close()
        store.close()


@pytest.mark.asyncio
@pytest.mark.parametrize("cancel", [True, False])
async def test_unfinished_turn_does_not_publish_timing(tmp_path, cancel):
    entered = asyncio.Event()
    release = asyncio.Event()

    class LLM:
        async def stream_segments(self, prompt):
            yield Segment(text="첫 번째.")
            await release.wait()
            raise RuntimeError("provider failed")

    class TTS:
        async def synthesize(self, text):
            entered.set()
            return wav_bytes()

    store = Store(tmp_path / "db.sqlite3")
    engine = Engine(store, LLM(), TTS())
    sid = store.create_session(SessionCreate(mode="assistant"))["id"]
    try:
        start = engine.start(sid, "안녕")
        turn = engine.turns[start["id"]]
        await asyncio.wait_for(entered.wait(), 2)
        if cancel:
            engine.cancel(sid, turn.id)
        release.set()
        await asyncio.wait_for(turn.task, 2)
        done = engine.snapshot(sid, turn.id)
        assert done["status"] == ("cancelled" if cancel else "error")
        assert done["timing_ms"] is None
        assert store.history(sid) == []
    finally:
        release.set()
        await engine.close()
        store.close()
