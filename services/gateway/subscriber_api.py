"""Private subscriber dialogue; all storage keys come from the authenticated buyer."""

import asyncio
import io
import time
import wave
from datetime import UTC, datetime
from typing import Literal
from uuid import UUID

import httpx
from fastapi import APIRouter, Depends, HTTPException, Request, Response
from pydantic import Field

from .contracts import TEEN_VOICES, Mode, StrictModel, Voice
from .policy import system_prompt
from .providers import SilentTTS, validate_wav
from .services import Services
from .subscriptions import Subscriptions

Style = Literal["calm", "bright"]
PROSODY = {
    "calm": (0.94, 0.29, "차분하고 여유로운 호흡으로 부드럽게 답하세요."),
    "bright": (1.06, 0.13, "밝고 활기찬 말투로 짧은 문장을 이어 가세요."),
}


class PaidTurn(StrictModel):
    text: str = Field(min_length=1, max_length=2000)
    request_id: UUID
    style: Style


def _combine(clips: list[bytes], style: Style) -> bytes:
    pace, pause, _ = PROSODY[style]
    output = io.BytesIO()
    with wave.open(output, "wb") as out:
        for i, clip in enumerate(clips):
            validate_wav(clip)
            with wave.open(io.BytesIO(clip), "rb") as src:
                fmt = (src.getnchannels(), src.getsampwidth(), src.getframerate())
                if i == 0:
                    first = fmt
                    out.setnchannels(fmt[0])
                    out.setsampwidth(fmt[1])
                    out.setframerate(round(fmt[2] * pace))
                elif fmt != first:
                    raise ValueError("Voice worker changed audio format")
                else:
                    out.writeframesraw(bytes(round(pause * out.getframerate()) * fmt[0] * fmt[1]))
                out.writeframesraw(src.readframes(src.getnframes()))
    return output.getvalue()


def subscriber_routes(db: Subscriptions, services: Services):
    router = APIRouter(prefix="/api/subscribers")
    runtime = services.default
    # A public deployment can keep the default preview in demo mode while
    # explicitly configuring cloud credentials for authenticated conversations.
    if runtime.id == "demo" and services.runtimes["cloud"].available:
        runtime = services.runtimes["cloud"]

    def scope_for_buyer(request: Request, character: Voice, mode: Mode):
        if request.state.subscriber["expires"] <= time.time():
            raise HTTPException(
                403, "월 이용 기간이 끝났습니다. 무료 데모를 계속 이용할 수 있어요."
            )
        if mode == "companion" and character in TEEN_VOICES:
            raise HTTPException(403, "소개팅 모드에서는 성인 캐릭터를 선택해 주세요.")
        return request.state.subscriber["buyer"], mode, character

    def still_active(request):
        key = request.headers["authorization"].removeprefix("Bearer ")
        current = db.authenticate(key)
        if not current or current["expires"] <= time.time():
            raise HTTPException(403, "이용 권한이 종료되었습니다.")

    active_buyers: dict[str, asyncio.Event] = {}

    async def generating(request: Request, buyer: str, operation):
        previous = active_buyers.get(buyer)
        if previous:
            # A replacement request can arrive while the aborted connection
            # is releasing its slot. Give that cleanup a bounded head start.
            try:
                await asyncio.wait_for(previous.wait(), 0.1)
            except TimeoutError:
                pass
        if buyer in active_buyers or len(active_buyers) >= 4:
            raise HTTPException(429, "이전 대화 또는 음성 생성이 끝난 뒤 다시 시도해 주세요.")
        released = active_buyers[buyer] = asyncio.Event()

        async def infer():
            try:
                await asyncio.wait_for(runtime.engine.inference.acquire(), runtime.engine.timeout)
            except TimeoutError as exc:
                raise HTTPException(503, "대화 모델이 사용 중입니다.") from exc
            try:
                still_active(request)
                return await operation()
            finally:
                runtime.engine.inference.release()

        async def disconnected():
            # FastAPI has already parsed the POST body. Speech GETs have no
            # request payload; their first ASGI message may still be http.request.
            while (await request.receive())["type"] != "http.disconnect":
                pass

        watcher = asyncio.create_task(disconnected())
        job = asyncio.create_task(infer())
        try:
            done, _ = await asyncio.wait((watcher, job), return_when=asyncio.FIRST_COMPLETED)
            if watcher in done:
                watcher.result()
                raise HTTPException(499, "클라이언트가 연결을 종료했습니다.")
            return job.result()
        finally:
            watcher.cancel()
            job.cancel()
            try:
                await asyncio.gather(job, watcher, return_exceptions=True)
            finally:
                del active_buyers[buyer]
                released.set()

    @router.get("/me")
    def membership(request: Request):
        expires = request.state.subscriber["expires"]
        return {
            "active": expires > time.time(),
            "expires": datetime.fromtimestamp(expires, UTC),
            "service": runtime.id,
            "dialogue_available": runtime.id != "demo" and runtime.available,
            "speech_available": not isinstance(runtime.engine.tts, SilentTTS),
        }

    @router.get("/dialogue/{mode}/{character}")
    def history(scope=Depends(scope_for_buyer)):
        return db.history(scope, 40)

    @router.post("/dialogue/{mode}/{character}")
    async def chat(request: Request, body: PaidTurn, scope=Depends(scope_for_buyer)):
        return await generating(request, scope[0], lambda: answer(request, body, scope))

    async def answer(request: Request, body: PaidTurn, scope):
        key = str(body.request_id)
        existing = db.exchange(scope, key)
        if existing:
            if existing["question"] != body.text or existing["style"] != body.style:
                raise HTTPException(409, "이미 다른 대화에 사용한 요청 번호입니다.")
            return existing
        if runtime.id == "demo" or not runtime.available:
            raise HTTPException(503, "서버에 구독 대화용 AI 모델을 설정해야 합니다.")
        history = db.history(scope, 8)
        messages = [
            {
                "role": "system",
                "content": system_prompt(scope[1], [], scope[2]) + " " + PROSODY[body.style][2],
            }
        ]
        for item in history:
            messages.extend(
                [
                    {"role": "user", "content": item["question"]},
                    {"role": "assistant", "content": item["answer"]},
                ]
            )
        messages.append({"role": "user", "content": body.text})
        try:
            reply = await asyncio.wait_for(
                runtime.engine.llm.reply(messages), timeout=runtime.engine.timeout
            )
        except (TimeoutError, httpx.HTTPError, ValueError, RuntimeError) as exc:
            raise HTTPException(502, "대화 모델에 연결할 수 없습니다.") from exc
        still_active(request)
        answer = "\n".join(" ".join(segment.text.split()) for segment in reply.segments)
        if not db.save(
            scope, (key, body.text, answer, body.style), history[-1]["id"] if history else None
        ):
            existing = db.exchange(scope, key)
            if existing and existing["question"] == body.text and existing["style"] == body.style:
                return existing
            raise HTTPException(409, "새 대화가 추가되었습니다. 기록을 다시 확인해 주세요.")
        return db.exchange(scope, key)

    @router.get("/dialogue/{mode}/{character}/{request_id}/speech")
    async def speech(request: Request, request_id: UUID, scope=Depends(scope_for_buyer)):
        return await generating(request, scope[0], lambda: synthesize(request, request_id, scope))

    async def synthesize(request: Request, request_id: UUID, scope):
        item = db.exchange(scope, str(request_id))
        if not item:
            raise HTTPException(404, "대화를 찾을 수 없습니다.")
        tts = runtime.engine.tts
        speak = getattr(tts, "synthesize_voice", None)
        clips = []
        try:
            async with asyncio.timeout(runtime.engine.timeout):
                # Reply validation bounds this to four segments of up to 400 characters each.
                for sentence in item["answer"].splitlines():
                    if not sentence.strip():
                        continue
                    clip = await (speak(sentence, scope[2]) if speak else tts.synthesize(sentence))
                    if not clip:
                        raise HTTPException(503, "서버에 한국어 음성 워커를 연결해야 합니다.")
                    clips.append(clip)
            audio = _combine(clips, item["style"])
        except (TimeoutError, httpx.HTTPError, ValueError, wave.Error, EOFError) as exc:
            raise HTTPException(502, "음성 합성에 실패했습니다.") from exc
        still_active(request)
        return Response(audio, media_type="audio/wav")

    return router
