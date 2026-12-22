import asyncio
from dataclasses import replace
from types import SimpleNamespace

import pytest
from fastapi.testclient import TestClient
from gateway.api import create_app
from gateway.config import Settings
from gateway.contracts import SessionCreate
from gateway.store import Store
from gateway.tests.test_speech import wav_bytes

TOKEN = "local-transcription-test-token-at-least-32-characters"


class ImmediateSTT:
    async def transcribe(self, data):
        return "오늘 일정 알려 줘."


async def finish(manager, sid, tid):
    for _ in range(100):
        result = manager.snapshot(sid, tid)
        if result["status"] not in {"queued", "transcribing"}:
            return result
        await asyncio.sleep(0.001)
    raise AssertionError("job did not finish")


@pytest.mark.asyncio
async def test_job_success_is_scoped_and_not_persisted(tmp_path):
    from gateway.transcription import Transcriptions

    store = Store(tmp_path / "db.sqlite3")
    a = store.create_session(SessionCreate(mode="assistant"))["id"]
    b = store.create_session(SessionCreate(mode="companion"))["id"]
    manager = Transcriptions(store, ImmediateSTT())
    job = manager.start(a, wav_bytes())
    done = await finish(manager, a, job["id"])
    assert done["status"] == "completed"
    assert done["text"] == "오늘 일정 알려 줘."
    assert store.history(a) == []
    assert store.history(b) == []
    with pytest.raises(KeyError):
        manager.snapshot(b, job["id"])
    with pytest.raises(KeyError):
        manager.cancel(b, job["id"])
    manager.cancel(a, job["id"])
    assert manager.snapshot(a, job["id"])["text"] is None
    await manager.close()
    store.close()


@pytest.mark.asyncio
async def test_cancel_discards_late_transcription_and_limits_queue(tmp_path):
    from gateway.transcription import Transcriptions

    entered = asyncio.Event()

    class SlowSTT:
        async def transcribe(self, data):
            entered.set()
            try:
                await asyncio.Event().wait()
            except asyncio.CancelledError:
                return "late text must disappear"

    store = Store(tmp_path / "db.sqlite3")
    manager = Transcriptions(store, SlowSTT())
    sessions = [store.create_session(SessionCreate(mode="assistant"))["id"] for _ in range(5)]
    jobs = [manager.start(s, wav_bytes()) for s in sessions[:4]]
    with pytest.raises(ValueError):
        manager.start(sessions[4], wav_bytes())
    await entered.wait()
    manager.cancel(sessions[0], jobs[0]["id"])
    await asyncio.sleep(0.01)
    result = manager.snapshot(sessions[0], jobs[0]["id"])
    assert result["status"] == "cancelled" and result["text"] is None
    assert result["timing_ms"] is None
    await manager.close()
    store.close()


@pytest.mark.asyncio
async def test_failure_and_new_job_invalidate_old_result(tmp_path):
    from gateway.transcription import Transcriptions

    class BrokenSTT:
        async def transcribe(self, data):
            raise RuntimeError("/private/path SECRET raw transcript")

    store = Store(tmp_path / "db.sqlite3")
    sid = store.create_session(SessionCreate(mode="assistant"))["id"]
    manager = Transcriptions(store, BrokenSTT())
    first = manager.start(sid, wav_bytes())
    failed = await finish(manager, sid, first["id"])
    assert failed["error"] == "STT_UNAVAILABLE_OR_INVALID_OUTPUT"
    assert failed["timing_ms"] is None
    assert "SECRET" not in str(failed)
    manager.provider = ImmediateSTT()
    second = manager.start(sid, wav_bytes())
    assert manager.snapshot(sid, first["id"])["status"] == "cancelled"
    assert (await finish(manager, sid, second["id"]))["text"]
    await manager.close()
    store.close()


async def test_full_transcription_queue_preserves_previous_result(tmp_path):
    from gateway.transcription import Transcriptions

    store = Store(tmp_path / "db.sqlite3")
    manager = Transcriptions(store, ImmediateSTT())
    sessions = [store.create_session(SessionCreate(mode="assistant"))["id"] for _ in range(5)]
    sid, *others = sessions
    data = wav_bytes()
    try:
        job = manager.start(sid, data)
        result = await finish(manager, sid, job["id"])
        queued = [manager.start(other, data) for other in others]
        with pytest.raises(ValueError):
            manager.start(sid, data)

        assert manager.snapshot(sid, job["id"]) == result
        manager.start(others[0], data)
        assert manager.snapshot(others[0], queued[0]["id"])["status"] == "cancelled"
    finally:
        await manager.close()
        store.close()


def test_settings_require_explicit_local_dependencies(tmp_path, monkeypatch):
    exe = tmp_path / "whisper-cli"
    exe.touch()
    model = tmp_path / "ggml-small.bin"
    model.touch()
    settings = Settings(
        token=TOKEN, data_dir=tmp_path, stt="whisper_cpp", whisper_cli=exe, whisper_model=model
    )
    assert settings.stt == "whisper_cpp"
    with pytest.raises(ValueError):
        replace(settings, whisper_cli=tmp_path / "missing")
    english = tmp_path / "ggml-small.en.bin"
    english.touch()
    with pytest.raises(ValueError):
        replace(settings, whisper_model=english)
    monkeypatch.setenv("STT_PROVIDER", "whisper_cpp")
    monkeypatch.setenv("WHISPER_CLI", str(exe))
    monkeypatch.setenv("WHISPER_MODEL", str(model))
    assert Settings.from_env().whisper_model == model


def test_api_default_disabled_and_guard_limits(tmp_path):
    app = create_app(Settings(token=TOKEN, data_dir=tmp_path))
    with TestClient(app, base_url="http://127.0.0.1:8765") as client:
        headers = {"Authorization": "Bearer " + TOKEN, "Content-Type": "audio/wav"}
        assert (
            client.post("/api/sessions/unknown/transcriptions", content=wav_bytes()).status_code
            == 401
        )
        client.headers["Authorization"] = "Bearer " + TOKEN
        sid = client.post("/api/sessions", json={"mode": "assistant"}).json()["id"]
        path = f"/api/sessions/{sid}/transcriptions"
        assert client.post(path, content=wav_bytes(), headers=headers).status_code == 503
        assert client.post(path, content=b"x" * 964097, headers=headers).status_code == 413
        assert client.post("/api/sessions", content=b"x" * 20000).status_code == 413
        assert client.get("/api/status").json()["stt_enabled"] is False


def test_api_recognition_contract_and_same_session_only(tmp_path):
    app = create_app(Settings(token=TOKEN, data_dir=tmp_path))
    # Replace only the unavailable external recognizer; exercise the actual manager/routes/guard.
    app.state.transcriptions.provider = ImmediateSTT()
    with TestClient(app, base_url="http://127.0.0.1:8765") as client:
        client.headers["Authorization"] = "Bearer " + TOKEN
        a = client.post("/api/sessions", json={"mode": "assistant"}).json()["id"]
        b = client.post("/api/sessions", json={"mode": "companion"}).json()["id"]
        path = f"/api/sessions/{a}/transcriptions"
        assert client.post(path, content=wav_bytes()).status_code == 415
        assert (
            client.post(path, content=b"webm", headers={"Content-Type": "audio/wav"}).status_code
            == 422
        )
        assert (
            client.post(
                "/api/sessions/missing/transcriptions",
                content=wav_bytes(),
                headers={"Content-Type": "audio/wav"},
            ).status_code
            == 404
        )
        response = client.post(
            path, content=wav_bytes(frames=16000), headers={"Content-Type": "audio/wav"}
        )
        assert response.status_code == 202
        tid = response.json()["id"]
        assert client.get(f"/api/sessions/{b}/transcriptions/{tid}").status_code == 404
        assert client.delete(f"/api/sessions/{b}/transcriptions/{tid}").status_code == 404
        for _ in range(100):
            result = client.get(path + "/" + tid).json()
            if result["status"] == "completed":
                break
        assert result["text"] == "오늘 일정 알려 줘."
        assert set(result["timing_ms"]) == {"queue", "inference"}
        assert all(value >= 0 for value in result["timing_ms"].values())
        assert client.get(f"/api/sessions/{a}/history").json() == []
        assert (
            client.post(f"/api/sessions/{a}/turns", json={"text": "새 메시지"}).status_code == 202
        )
        assert client.get(path + "/" + tid).json()["status"] == "cancelled"
        assert client.delete(path + "/" + tid).status_code == 204


@pytest.mark.asyncio
@pytest.mark.parametrize("first_age", [299, 301])
async def test_expired_transcript_does_not_block_a_new_text_turn(tmp_path, monkeypatch, first_age):
    from gateway.transcription import Transcriptions

    store = Store(tmp_path / "db.sqlite3")
    sid = store.create_session(SessionCreate(mode="assistant"))["id"]
    manager = Transcriptions(store, ImmediateSTT())
    job = manager.start(sid, wav_bytes())
    await finish(manager, sid, job["id"])
    created = manager.jobs[job["id"]].created
    ages = iter([first_age, 301])
    clock = SimpleNamespace(monotonic=lambda: created + next(ages, 301))
    monkeypatch.setattr("gateway.transcription.time", clock)
    manager.cancel_session(sid)
    assert sid not in manager.current
    await manager.close()
    store.close()


@pytest.mark.parametrize("cancel_first", [True, False])
async def test_shutdown_does_not_interrupt_stt_provider_cleanup(tmp_path, cancel_first):
    from gateway.transcription import Transcriptions

    entered = asyncio.Event()
    cleanup_started = asyncio.Event()
    release = asyncio.Event()
    cleaned = asyncio.Event()

    class SlowCleanupSTT:
        async def transcribe(self, data):
            entered.set()
            try:
                await asyncio.Event().wait()
            finally:
                cleanup_started.set()
                await release.wait()
                cleaned.set()

    store = Store(tmp_path / "db.sqlite3")
    manager = Transcriptions(store, SlowCleanupSTT())
    sid = store.create_session(SessionCreate(mode="assistant"))["id"]
    closes = []
    try:
        job = manager.start(sid, wav_bytes())
        task = manager.jobs[job["id"]].task
        await asyncio.wait_for(entered.wait(), 2)
        if cancel_first:
            manager.cancel(sid, job["id"])
        else:
            closes.append(asyncio.create_task(manager.close()))
        await asyncio.wait_for(cleanup_started.wait(), 2)
        closes.append(asyncio.create_task(manager.close()))
        await asyncio.sleep(0)
        assert task.cancelling() == 1
        assert manager.inference.locked()
        assert not cleaned.is_set()
        release.set()
        await asyncio.wait_for(asyncio.gather(*closes), 2)
        assert cleaned.is_set()
        assert not manager.inference.locked()
        assert not manager.jobs
        assert not manager.current
        assert store.history(sid) == []
    finally:
        release.set()
        await asyncio.gather(*closes, return_exceptions=True)
        await manager.close()
        store.close()


@pytest.mark.asyncio
async def test_stt_timing_is_monotonic_session_scoped_and_discarded_on_cancel(
    tmp_path, monkeypatch
):
    from gateway.transcription import Transcriptions

    entered = asyncio.Event()
    release = asyncio.Event()
    clock = [100.0]
    monkeypatch.setattr("gateway.transcription.time", SimpleNamespace(monotonic=lambda: clock[0]))

    class ControlledSTT:
        async def transcribe(self, data):
            entered.set()
            await release.wait()
            return "안녕하세요."

    store = Store(tmp_path / "db.sqlite3")
    manager = Transcriptions(store, ControlledSTT())
    sid = store.create_session(SessionCreate(mode="assistant"))["id"]
    other = store.create_session(SessionCreate(mode="companion"))["id"]
    try:
        job = manager.start(sid, wav_bytes())
        tid = job["id"]
        # The dataclass captures the real clock factory at import time.
        manager.jobs[tid].created = clock[0]
        assert job["timing_ms"] is None
        clock[0] = 100.125
        await asyncio.wait_for(entered.wait(), 2)
        running = manager.snapshot(sid, tid)
        assert running["status"] == "transcribing"
        assert running["timing_ms"] is None
        clock[0] = 100.375
        release.set()
        done = await finish(manager, sid, tid)
        assert done["status"] == "completed"
        assert done["timing_ms"] == {"queue": 125, "inference": 250}
        with pytest.raises(KeyError):
            manager.snapshot(other, tid)
        done["timing_ms"]["queue"] = 999
        assert manager.snapshot(sid, tid)["timing_ms"]["queue"] == 125
        manager.cancel(sid, tid)
        assert manager.snapshot(sid, tid)["timing_ms"] is None
        assert store.history(sid) == []
    finally:
        release.set()
        await manager.close()
        store.close()


@pytest.mark.parametrize("before_start", [True, False])
async def test_direct_stt_cancellation_releases_queue_and_session(tmp_path, before_start):
    from gateway.transcription import Transcriptions

    entered = asyncio.Event()

    class CancelledSTT:
        async def transcribe(self, data):
            entered.set()
            raise asyncio.CancelledError

    store = Store(tmp_path / "db.sqlite3")
    manager = Transcriptions(store, CancelledSTT())
    sid = store.create_session(SessionCreate(mode="assistant"))["id"]
    other = store.create_session(SessionCreate(mode="companion"))["id"]
    try:
        job = manager.start(sid, wav_bytes())
        task = manager.jobs[job["id"]].task
        if before_start:
            task.cancel()
        await asyncio.wait_for(asyncio.gather(task, return_exceptions=True), 2)
        assert entered.is_set() is not before_start
        assert job["id"] in manager.jobs
        cancelled = manager.snapshot(sid, job["id"])
        assert cancelled["status"] == "cancelled"
        assert cancelled["text"] is None
        assert cancelled["error"] is None
        assert cancelled["timing_ms"] is None
        assert sid not in manager.current
        assert task not in manager.tasks
        assert not manager.inference.locked()
        with pytest.raises(KeyError):
            manager.snapshot(other, job["id"])

        manager.provider = ImmediateSTT()
        next_job = manager.start(sid, wav_bytes())
        assert (await finish(manager, sid, next_job["id"]))["status"] == "completed"
        assert store.history(sid) == []
    finally:
        await manager.close()
        store.close()


async def test_prestart_cancel_callback_cannot_clear_replacement_job(tmp_path):
    from gateway.transcription import Transcriptions

    store = Store(tmp_path / "db.sqlite3")
    manager = Transcriptions(store, ImmediateSTT())
    sid = store.create_session(SessionCreate(mode="assistant"))["id"]
    try:
        first = manager.start(sid, wav_bytes())
        old_task = manager.jobs[first["id"]].task
        old_task.cancel()
        second = manager.start(sid, wav_bytes())
        await asyncio.wait_for(asyncio.gather(old_task, return_exceptions=True), 2)
        assert manager.snapshot(sid, first["id"])["status"] == "cancelled"
        assert manager.current[sid] == second["id"]
        assert (await finish(manager, sid, second["id"]))["status"] == "completed"
    finally:
        await manager.close()
        store.close()
