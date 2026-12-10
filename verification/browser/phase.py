"""Measure the compositor phase at normal idle / live Korean reply handoffs."""

import argparse
import json
import os
import re
import secrets
import sys
import tempfile
from pathlib import Path

from playwright.sync_api import expect, sync_playwright


def main():
    repo = Path(os.environ.get("APP", Path.cwd()))
    sys.path[:0] = [str(repo / "scripts"), str(repo / "services")]
    from avatar_studio_smoke import verify_native_video
    from cast_voice_smoke import loopback_server
    from gateway.api import create_app
    from gateway.config import Settings

    p = argparse.ArgumentParser()
    p.add_argument("dist", type=Path)
    p.add_argument("mode")
    p.add_argument("--output", type=Path, help="directory for the frame traces and screenshots")
    p.add_argument(
        "--require-continuity",
        action="store_true",
        help="assert playback advances from the same breathing phase",
    )
    a = p.parse_args()
    out = a.output or (Path(__file__).resolve().parent / a.mode)
    out.mkdir(parents=True, exist_ok=True)
    token = secrets.token_urlsafe(32)
    recording = (repo / "apps/web/src/audio3d/seorin-dialogue.mp3").read_bytes()
    with (
        tempfile.TemporaryDirectory() as tmp,
        loopback_server(
            lambda port: create_app(
                Settings(port=port, token=token, data_dir=Path(tmp), web_dir=a.dist)
            )
        ) as base,
        sync_playwright() as pw,
    ):
        chromium = pw.chromium.launch(
            executable_path=os.environ.get("SMOKE_BROWSER_EXECUTABLE", "/usr/bin/chromium"),
            args=["--autoplay-policy=user-gesture-required"],
        )
        result = []
        for label, profile in [
            ("desktop", {"viewport": {"width": 1240, "height": 850}}),
            ("mobile", {**pw.devices["Pixel 7"], "device_scale_factor": 1}),
        ]:
            context = chromium.new_context(**profile)
            page = context.new_page()
            page.goto(base)
            page.get_by_label("연결 토큰", exact=True).fill(token)
            page.get_by_role("button", name="연결", exact=True).click()
            page.get_by_role("button", name="가상 소개팅", exact=True).click()
            stage = page.locator('.workspace [data-character-video="서린"]')
            verify_native_video(page, stage).dispose()

            def reply(route):
                if route.request.method == "POST":
                    route.fulfill(json={"id": "voice-check", "status": "queued", "segments": []})
                elif route.request.method == "DELETE":
                    route.fulfill(status=204)
                else:
                    route.fulfill(
                        json={
                            "id": "voice-check",
                            "status": "completed",
                            "segments": [
                                {
                                    "text": "오늘 하루는 어땠어요?",
                                    "gesture": "idle",
                                    "audio_id": "sample",
                                }
                            ],
                        }
                    )

            page.route(re.compile(r"/api/sessions/[^/]+/turns(?:/voice-check)?$"), reply)
            page.route(
                "**/audio/sample",
                lambda route: route.fulfill(content_type="audio/mpeg", body=recording),
            )
            stage.evaluate("""s=>{
              const timeline=[],postures=new Set(),mouth=new Set();window.measurePhase={timeline,mouth,postures};
              const mount=v=>{
                const trace={kind:v.dataset.liveTrack?'live':'normal',first:null,last:null,frames:0,url:v.src,duration:0,firstAt:null,lastAt:null};timeline.push(trace);
                const frame=(_t,m)=>{
                  if(!v.isConnected)return;
                  if(!s.querySelector('.cast-held-frame > *')){
                    trace.first??=m.mediaTime;trace.last=m.mediaTime;trace.frames++;trace.url=v.src;trace.duration=v.duration;trace.firstAt??=_t;trace.lastAt=_t;
                    if(v.dataset.liveTrack){
                      mouth.add(s.querySelector('.live-cast-mouth')?.getAttribute('viewBox'));
                      postures.add(s.querySelector('.live-cast-anchor')?.getAttribute('transform'));
                    }
                  }
                  v.requestVideoFrameCallback(frame);
                };v.requestVideoFrameCallback(frame);
              };
              const seen=new WeakSet();
              const update=()=>{const v=s.querySelector('video');if(v&&!seen.has(v)){seen.add(v);mount(v);}};
              new MutationObserver(update).observe(s,{childList:true,subtree:true});update();
            }""")
            page.wait_for_timeout(700)
            page.get_by_label("메시지", exact=True).fill("목소리를 들려주세요.")
            page.get_by_role("button", name="전송", exact=True).click()
            expect(stage.locator('[data-live-track="idle"]')).to_be_visible()
            page.wait_for_function(
                "() => window.measurePhase.mouth.size>=4 && measurePhase.postures.size>=3"
            )
            stage.screenshot(path=str(out / f"{label}-live-idle.png"))
            expect(stage.locator('[data-live-track="idle"]')).to_have_count(0, timeout=15000)
            page.wait_for_function(
                "() => window.measurePhase.timeline.length===3 && measurePhase.timeline[2].frames>=3"
            )
            m = page.evaluate("""()=>{
              const {timeline,mouth,postures}=measurePhase;
              const phaseErrors=timeline.slice(1).map((t,i)=>{
                const difference=Math.abs(t.first-timeline[i].last);
                return +Math.min(difference,t.duration-difference).toFixed(3);
              });
              const presentationGapMs=timeline.slice(1).map((t,i)=>Math.round(t.firstAt-timeline[i].lastAt));
              return {timeline,mouthShapes:mouth.size,trackedPoses:postures.size,phaseErrors,presentationGapMs};
            }""")
            assert len(set(x["url"] for x in m["timeline"])) == 1, m
            if a.require_continuity:
                for difference, wall_gap in zip(m["phaseErrors"], m["presentationGapMs"]):
                    assert difference <= 0.05 + wall_gap / 1000, m
            result.append({"device": label, **m})
            print(result[-1], flush=True)
            context.close()
        (out / "phase.json").write_text(json.dumps(result, indent=2))
        chromium.close()


if __name__ == "__main__":
    main()
