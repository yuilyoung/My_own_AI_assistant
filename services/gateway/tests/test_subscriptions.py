from concurrent.futures import ThreadPoolExecutor
from datetime import UTC, datetime
from uuid import uuid4

import pytest
from fastapi.testclient import TestClient
from gateway.api import create_app
from gateway.config import Settings
from gateway.contracts import Reply
from gateway.subscriptions import Subscriptions
from gateway.tests.test_providers import wav_bytes

ADMIN = "local-admin-credential-that-is-long-enough"


def bearer(key):
    return {"Authorization": "Bearer " + key}


def test_calendar_month_grant_is_idempotent_across_processes(tmp_path):
    db = Subscriptions(tmp_path)
    jan = datetime(2028, 1, 31, 18, tzinfo=UTC)
    key, expiry = db.grant("buyer-a", "receipt-01", now=jan)
    assert expiry == datetime(2028, 2, 29, 18, tzinfo=UTC)
    assert db.authenticate(key)["buyer"] == "buyer-a"
    assert db.grant(" buyer-a ", " receipt-01 ", now=jan) == (None, expiry)
    with ThreadPoolExecutor(2) as pool:
        renewals = list(pool.map(lambda _: db.grant("buyer-a", "receipt-02", now=jan), range(2)))
    assert renewals == [(None, datetime(2028, 3, 29, 18, tzinfo=UTC))] * 2
    with pytest.raises(ValueError):
        db.grant("buyer-b", "receipt-02", now=jan)
    replacement = db.rotate("buyer-a")
    assert db.authenticate(key) is None
    assert db.authenticate(replacement)["buyer"] == "buyer-a"


def test_history_audio_and_subscription_isolation(tmp_path):
    app = create_app(Settings(data_dir=tmp_path, token=ADMIN, llm="ollama"))
    db = Subscriptions(tmp_path)
    a, _ = db.grant("alice", "order-a")
    b, _ = db.grant("bob", "order-b")
    expired, _ = db.grant("expired", "order-c", now=datetime(2020, 1, 1, tzinfo=UTC))
    seen = []

    async def reply(messages):
        seen.append(messages)
        return Reply.model_validate({"segments": [{"text": "반가워요."}]})

    class Speaker:
        async def synthesize_voice(self, text, character):
            assert character == "isol"
            return wav_bytes()

    app.state.engine.llm.reply = reply
    app.state.engine.tts = Speaker()
    path = "/api/subscribers/dialogue/assistant/isol"
    body = {"text": "오늘은 봄이네요", "request_id": str(uuid4()), "style": "bright"}
    with TestClient(app, base_url="http://127.0.0.1:8765") as c:
        assert c.get("/api/status", headers=bearer(a)).status_code == 401
        assert c.get(path, headers=bearer(ADMIN)).status_code == 401
        assert c.get(path).status_code == 401
        assert c.post(path, headers=bearer(expired), json=body).status_code == 403
        assert c.get("/api/subscribers/me", headers=bearer(expired)).json()["active"] is False
        assert c.get("/").status_code == 200
        result = c.post(path, headers=bearer(a), json=body)
        assert result.status_code == 200, result.text
        assert c.post(path, headers=bearer(a), json=body).json() == result.json()
        assert len(seen) == 1
        assert c.get(path, headers=bearer(b)).json() == []
        assert c.get(path.replace("assistant", "companion"), headers=bearer(a)).json() == []
        assert c.get(path.replace("isol", "seorin"), headers=bearer(a)).json() == []
        assert c.get(path, headers=bearer(a)).json() == [result.json()]
        audio = path + "/" + body["request_id"] + "/speech"
        assert c.get(audio, headers=bearer(b)).status_code == 404
        assert c.get(audio, headers=bearer(expired)).status_code == 403
        assert c.get(audio, headers=bearer(a)).content.startswith(b"RIFF")
        for teen in ["hana", "doyun"]:
            assert (
                c.post(
                    f"/api/subscribers/dialogue/companion/{teen}", headers=bearer(a), json=body
                ).status_code
                == 403
            )


def test_expiry_during_inference_discards_unpaid_result(tmp_path):
    app = create_app(Settings(data_dir=tmp_path, token=ADMIN, llm="ollama"))
    db = Subscriptions(tmp_path)
    key, _ = db.grant("buyer", "receipt")

    async def expire_while_replying(_messages):
        with db.connection() as connection:
            connection.execute("UPDATE buyers SET expires=0 WHERE buyer='buyer'")
        return Reply.model_validate({"segments": [{"text": "대화 응답"}]})

    app.state.engine.llm.reply = expire_while_replying
    with TestClient(app, base_url="http://127.0.0.1:8765") as c:
        path = "/api/subscribers/dialogue/assistant/isol"
        response = c.post(
            path,
            headers=bearer(key),
            json={"text": "안녕", "request_id": str(uuid4()), "style": "calm"},
        )
        assert response.status_code == 403
        assert db.history(("buyer", "assistant", "isol"), 1) == []


def test_paid_styles_change_both_pace_and_phrase_gap():
    import io
    import wave

    from gateway.subscriber_api import _combine

    samples = [wav_bytes(), wav_bytes()]
    durations = {}
    for style in ("calm", "bright"):
        with wave.open(io.BytesIO(_combine(samples, style))) as wav:
            durations[style] = (wav.getframerate(), wav.getnframes())
    assert durations["calm"][0] < durations["bright"][0]
    assert durations["calm"][1] > durations["bright"][1]


async def test_concurrent_paid_requests_reserve_capacity_before_inference(tmp_path):
    import asyncio

    import httpx

    app = create_app(Settings(data_dir=tmp_path, token=ADMIN, llm="ollama"))
    db = Subscriptions(tmp_path)
    key, _ = db.grant("buyer", "receipt")
    started, finish = asyncio.Event(), asyncio.Event()
    calls = []

    async def hold(prompt):
        calls.append(prompt)
        started.set()
        await finish.wait()
        return Reply.model_validate({"segments": [{"text": "한 번만 답합니다."}]})

    app.state.engine.llm.reply = hold
    path = "/api/subscribers/dialogue/assistant/isol"
    turn = {"text": "안녕", "request_id": str(uuid4()), "style": "calm"}
    async with httpx.AsyncClient(
        transport=httpx.ASGITransport(app=app),
        base_url="http://127.0.0.1:8765",
        headers=bearer(key),
    ) as client:
        first = asyncio.create_task(client.post(path, json=turn))
        await asyncio.wait_for(started.wait(), 2)
        try:
            duplicate = await asyncio.wait_for(client.post(path, json=turn), 1)
            assert duplicate.status_code == 429
        finally:
            finish.set()
            assert (await first).status_code == 200
        assert len(calls) == 1
        assert (await client.post(path, json=turn)).status_code == 200
        assert len(calls) == 1
    await app.state.services.close()


def test_cross_process_delayed_duplicate_keeps_committed_exchange(tmp_path):
    db = Subscriptions(tmp_path)
    db.grant("buyer", "receipt")
    scope = ("buyer", "assistant", "isol")
    item = (str(uuid4()), "질문", "응답", "calm")
    assert db.save(scope, item, None)
    committed = db.history(scope, 1)[0]
    assert not db.save(scope, item, committed["id"])
    assert db.history(scope, 2) == [committed]


@pytest.mark.parametrize("phase", ["waiting", "chat", "speech"])
async def test_disconnected_buyer_releases_queued_or_running_inference(tmp_path, phase):
    import asyncio
    import json

    import httpx

    app = create_app(Settings(data_dir=tmp_path, token=ADMIN, llm="ollama"))
    engine = app.state.engine
    db = Subscriptions(tmp_path)
    key, _ = db.grant("alice", "paid")
    started, cancelled = asyncio.Event(), asyncio.Event()
    request_id = str(uuid4())
    scope = ("alice", "assistant", "isol")

    async def hold(*_args):
        started.set()
        try:
            await asyncio.Future()
        finally:
            cancelled.set()

    if phase == "waiting":

        class QueueProbe(asyncio.Semaphore):
            async def acquire(self):
                started.set()
                return await super().acquire()

        engine.inference = QueueProbe()
        await engine.inference.acquire()
        started.clear()
    engine.llm.reply = hold
    method = "POST"
    path = "/api/subscribers/dialogue/assistant/isol"
    payload = json.dumps({"request_id": request_id, "style": "calm", "text": "질문"}).encode()
    if phase == "speech":

        class Speaker:
            synthesize_voice = staticmethod(hold)

        engine.tts = Speaker()
        db.save(scope, (request_id, "질문", "음성", "calm"), None)
        method, path, payload = "GET", f"{path}/{request_id}/speech", b""

    messages = asyncio.Queue()
    await messages.put({"type": "http.request", "body": payload, "more_body": False})
    sent = []

    async def send(message):
        sent.append(message)

    from_client = {
        "type": "http",
        "http_version": "1.1",
        "method": method,
        "path": path,
        "raw_path": path.encode(),
        "scheme": "http",
        "query_string": b"",
        "headers": [
            (b"host", b"127.0.0.1:8765"),
            (b"authorization", ("Bearer " + key).encode()),
            (b"content-type", b"application/json"),
        ],
        "server": ("127.0.0.1", 8765),
        "client": ("127.0.0.1", 8888),
    }
    first = asyncio.create_task(app(from_client, messages.get, send))
    await asyncio.wait_for(started.wait(), 2)
    await messages.put({"type": "http.disconnect"})
    await asyncio.wait_for(first, 2)
    assert sent[0]["status"] == 499
    if phase == "waiting":
        assert engine.inference.locked()  # Still owned by the original holder.
        engine.inference.release()
    else:
        assert cancelled.is_set()
    assert not engine.inference.locked()
    assert len(db.history(scope, 10)) == (1 if phase == "speech" else 0)

    async def normal(_messages):
        return Reply.model_validate({"segments": [{"text": "새 캐릭터예요."}]})

    engine.llm.reply = normal
    async with httpx.AsyncClient(
        transport=httpx.ASGITransport(app=app),
        base_url="http://127.0.0.1:8765",
        headers=bearer(key),
    ) as c:
        assert (
            await c.post(
                "/api/subscribers/dialogue/assistant/jihu",
                json={"request_id": str(uuid4()), "style": "calm", "text": "안녕"},
            )
        ).status_code == 200
    await app.state.services.close()
