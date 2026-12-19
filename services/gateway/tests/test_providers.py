import asyncio
import io
import json
import wave

import httpx
import pytest
from gateway.config import Settings
from gateway.providers import MeloTTS, OllamaLLM, validate_wav
from pydantic import ValidationError


def wav_bytes(channels=1, width=2, rate=22050):
    buf = io.BytesIO()
    with wave.open(buf, "wb") as w:
        w.setnchannels(channels)
        w.setsampwidth(width)
        w.setframerate(rate)
        w.writeframes(b"\0" * (rate * channels * width // 10))
    return buf.getvalue()


def test_valid_and_truncated_wav():
    validate_wav(wav_bytes())
    with pytest.raises(ValueError):
        validate_wav(wav_bytes()[:-10])


async def test_demo_is_fixed_and_guides_users_to_windows_and_web_services():
    from gateway.providers import DemoLLM

    reply = await DemoLLM().reply([{"role": "user", "content": "do-not-echo-this"}])
    assert reply.segments[0].gesture == "bow"
    followup = await DemoLLM().reply(
        [
            {"role": "user", "content": "안녕하세요."},
            {"role": "assistant", "content": reply.segments[0].text},
            {"role": "user", "content": "네, 안내를 읽었어요."},
        ]
    )
    assert followup.segments[0].gesture == "idle"
    text = reply.segments[0].text
    assert "연결 확인용 고정 응답입니다." in text
    assert "Claude 구독" in text
    assert "로컬 Ollama 또는 클라우드 API" in text
    assert "do-not-echo-this" not in text


@pytest.mark.parametrize("args", [{"channels": 3}, {"width": 1}, {"rate": 96000}])
def test_invalid_audio_contract(args):
    with pytest.raises(ValueError):
        validate_wav(wav_bytes(**args))


async def test_ollama_structured_request_and_no_thinking_output():
    calls = []
    segment = {"text": "무엇이 궁금하세요?", "emotion": "curious", "gesture": "tilt"}

    def handler(request):
        calls.append(request)
        if request.url.path == "/api/show":
            return httpx.Response(200, json={"details": {}})
        body = json.loads(request.content)
        assert body["think"] is False and body["stream"] is False
        assert body["format"]["additionalProperties"] is False
        fields = body["format"]["$defs"]["Segment"]["properties"]
        assert "curious" in fields["emotion"]["enum"]
        assert "tilt" in fields["gesture"]["enum"]
        return httpx.Response(
            200,
            json={
                "message": {
                    "content": json.dumps({"segments": [segment]}),
                    "thinking": "hidden",
                }
            },
        )

    reply = await OllamaLLM(Settings(), httpx.MockTransport(handler)).reply([])
    assert reply.segments[0].model_dump() == segment
    assert len(calls) == 2


async def test_cloud_model_rejected_before_chat():
    def handler(request):
        assert request.url.path == "/api/show"
        return httpx.Response(200, json={"remote_host": "https://ollama.com"})

    with pytest.raises(ValueError):
        await OllamaLLM(Settings(), httpx.MockTransport(handler)).reply([])


async def test_provider_redirect_is_not_followed():
    calls = []

    def handler(request):
        calls.append(request)
        return httpx.Response(302, headers={"Location": "https://outside.example"})

    with pytest.raises(httpx.HTTPStatusError):
        await OllamaLLM(Settings(), httpx.MockTransport(handler)).reply([])
    assert len(calls) == 1


async def test_invalid_provider_payload_fails_closed():
    def handler(request):
        if request.url.path == "/api/show":
            return httpx.Response(200, json={})
        return httpx.Response(
            200, json={"message": {"content": '{"segments":[{"text":"hi","gesture":"shell"}]}'}}
        )

    with pytest.raises(ValidationError):
        await OllamaLLM(Settings(), httpx.MockTransport(handler)).reply([])


async def test_melo_http_and_auth():
    secret = "worker-token-with-at-least-thirty-two-characters"

    def handler(request):
        assert request.headers["authorization"] == "Bearer " + secret
        assert json.loads(request.content) == {"text": "안녕하세요"}
        return httpx.Response(200, content=wav_bytes(), headers={"Content-Type": "audio/wav"})

    s = Settings(tts="melo", melo_token=secret)
    assert await MeloTTS(s, httpx.MockTransport(handler)).synthesize("안녕하세요") == wav_bytes()


@pytest.mark.parametrize("status", [401, 503])
async def test_melo_does_not_retry_non_busy_errors(status):
    calls = []

    def handler(request):
        calls.append(request)
        return httpx.Response(status)

    s = Settings(tts="melo", melo_token="worker-token-with-at-least-thirty-two-characters")
    with pytest.raises(httpx.HTTPStatusError):
        await MeloTTS(s, httpx.MockTransport(handler)).synthesize("새 응답")
    assert len(calls) == 1


async def test_melo_recovers_after_previous_inference_is_busy():
    requests = []

    def handler(request):
        requests.append(json.loads(request.content))
        if len(requests) == 1:
            return httpx.Response(429)
        return httpx.Response(200, content=wav_bytes())

    s = Settings(
        tts="melo", melo_token="worker-token-with-at-least-thirty-two-characters", timeout=2
    )
    assert await MeloTTS(s, httpx.MockTransport(handler)).synthesize("새 응답") == wav_bytes()
    assert requests == [{"text": "새 응답"}] * 2


async def test_melo_busy_wait_is_bounded_and_cancellable():
    started = asyncio.Event()

    def handler(request):
        started.set()
        return httpx.Response(429)

    s = Settings(
        tts="melo", melo_token="worker-token-with-at-least-thirty-two-characters", timeout=0.05
    )
    tts = MeloTTS(s, httpx.MockTransport(handler))
    with pytest.raises(TimeoutError):
        await tts.synthesize("시간 초과")

    started.clear()
    tts = MeloTTS(
        Settings(
            tts="melo", melo_token="worker-token-with-at-least-thirty-two-characters", timeout=2
        ),
        httpx.MockTransport(handler),
    )
    task = asyncio.create_task(tts.synthesize("취소"))
    try:
        await asyncio.wait_for(started.wait(), 1)
    finally:
        task.cancel()
        with pytest.raises(asyncio.CancelledError):
            await task


@pytest.mark.parametrize("provider", ["melo", "supertonic"])
async def test_local_tts_busy_backoff_resets_and_is_capped(provider, monkeypatch):
    from gateway.providers import SupertonicTTS

    delays = []
    requests = []
    responses = iter([429] * 5 + [200, 429, 200])

    async def record_delay(delay):
        delays.append(delay)

    def handler(request):
        requests.append(json.loads(request.content))
        status = next(responses)
        return httpx.Response(status, content=wav_bytes() if status == 200 else b"")

    monkeypatch.setattr("gateway.providers.asyncio.sleep", record_delay)
    token = "worker-token-with-at-least-thirty-two-characters"
    settings = Settings(tts=provider, melo_token=token, supertonic_token=token, timeout=2)
    worker = (MeloTTS if provider == "melo" else SupertonicTTS)(
        settings, httpx.MockTransport(handler)
    )
    assert await worker.synthesize("첫 응답") == wav_bytes()
    assert await worker.synthesize("다음 응답") == wav_bytes()
    assert delays == pytest.approx([0.1, 0.2, 0.4, 0.5, 0.5, 0.1])
    assert [request["text"] for request in requests] == ["첫 응답"] * 6 + ["다음 응답"] * 2
