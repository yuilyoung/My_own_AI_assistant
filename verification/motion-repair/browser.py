"""Play every signed cast film on desktop and mobile via the guest studio's own buttons."""

import argparse
import hashlib
import json
import secrets
import sys
import tempfile
from pathlib import Path

from playwright.sync_api import sync_playwright

SAMPLES = {
    "idle": None,
    "bow": "인사하기",
    "wave": "손인사",
    "point": "가리키기",
    "tilt": "갸웃하기",
    "nod": "끄덕이기",
    "greeting": "인사말 듣기",
    "intro": "자기소개 듣기",
    "dialogue": "대화 샘플 듣기",
}
ACTORS = ("hana", "isol", "seorin", "doyun", "jihu", "hyeonu")
SPOKEN = ("greeting", "intro", "dialogue")
SELECTOR = "#studio-preview video:not([data-gesture-return])"


def digest(path):
    return hashlib.sha256(path.read_bytes()).hexdigest()


def capture_bow(page, video, profile, actor, output):
    output.mkdir(parents=True, exist_ok=True)
    stage = page.locator("#studio-preview .studio-stage")
    stage.scroll_into_view_if_needed()
    for label, seconds in (("1", 0.10), ("11", 1.10)):
        video.evaluate(
            """(v,t)=>new Promise(resolve=>{
                v.pause();
                v.addEventListener('seeked', resolve, {once:true});
                v.currentTime = t;
            })""",
            seconds,
        )
        if abs(video.evaluate("v=>v.currentTime") - seconds) > 1 / 60:
            raise ValueError(f"{profile}/{actor} did not seek to {seconds}")
        prefix = "mobile-" if profile == "mobile" else ""
        stage.screenshot(path=output / f"{prefix}{actor}-{label}.png")


def run(args):
    sys.path[:0] = [str(args.app / "scripts"), str(args.app / "services")]
    from cast_voice_smoke import loopback_server
    from gateway.api import create_app
    from gateway.config import Settings

    signed = {digest(path): path.name for path in (args.dist / "assets").glob("*.mp4")}
    if len(signed) != 54:
        raise ValueError("Expected 54 distinct distributed films")
    result = {"entry_sha256": digest(args.dist / "index.html"), "profiles": {}}
    with (
        tempfile.TemporaryDirectory() as tmp,
        loopback_server(
            lambda port: create_app(
                Settings(
                    port=port,
                    token=secrets.token_urlsafe(48),
                    data_dir=Path(tmp),
                    web_dir=args.dist.resolve(),
                )
            )
        ) as base,
        sync_playwright() as pw,
    ):
        browser = pw.chromium.launch(executable_path=args.chromium)
        result["chromium"] = browser.version
        for name, opts in (
            ("desktop", {"viewport": {"width": 1365, "height": 900}}),
            ("mobile", pw.devices["Pixel 7"]),
        ):
            with browser.new_context(**opts) as ctx:
                page = ctx.new_page()
                errors = []
                page.on("pageerror", lambda exc, dest=errors: dest.append(str(exc)))
                page.goto(base, wait_until="networkidle")
                old = None
                captured = []
                switched = 0

                def confirm_retired(page, handle):
                    page.wait_for_function(
                        "v => v.paused && !v.isConnected && !v.getAttribute('src')",
                        arg=handle,
                    )
                    handle.dispose()

                for actor in ACTORS:
                    page.locator(f'.cast-grid-3d [data-character="{actor}"]').click()
                    if old is not None:
                        confirm_retired(page, old)
                        switched += 1
                    for take, label in SAMPLES.items():
                        if label:
                            page.locator("#studio-preview").get_by_role(
                                "button", name=label, exact=True
                            ).click()
                        expected = digest(
                            args.app / "apps/web/src/cast-video" / actor / f"{take}.mp4"
                        )
                        path = signed[expected]
                        page.wait_for_function(
                            """([s,p])=>{const v=document.querySelector(s);return v && v.currentSrc.endsWith('/'+p) &&
                                !v.paused && v.readyState >= 2 && v.currentTime > .035}""",
                            arg=[SELECTOR, path],
                            timeout=12000,
                        )
                        video = page.locator(SELECTOR)
                        stats = video.evaluate("""v=>new Promise((resolve,reject)=>{
                            const timer=setTimeout(()=>reject(new Error('no presented video frames')),4000);
                            let start;
                            function observe(t,m){
                                if(!start)start=m;
                                if(m.mediaTime-start.mediaTime<.10){v.requestVideoFrameCallback(observe);return}
                                clearTimeout(timer);
                                resolve({media_seconds:m.mediaTime-start.mediaTime,
                                    submitted:m.presentedFrames-start.presentedFrames,
                                    width:v.videoWidth,height:v.videoHeight,muted:v.muted,
                                    audio_bytes:v.webkitAudioDecodedByteCount});
                            }
                            v.requestVideoFrameCallback(observe);
                        })""")
                        if (
                            stats["submitted"] < 2
                            or [stats["width"], stats["height"]] != [384, 640]
                            or stats["muted"] == (take in SPOKEN)
                            or (take in SPOKEN and not stats["audio_bytes"])
                        ):
                            raise ValueError((actor, take, stats))
                        captured.append(
                            {
                                "actor": actor,
                                "take": take,
                                "file": path,
                                "sha256": expected,
                                **stats,
                            }
                        )
                        if args.stills and take == "bow":
                            capture_bow(page, video, name, actor, args.stills)
                    old = page.locator(SELECTOR).element_handle()
                page.locator('.cast-grid-3d [data-character="hana"]').click()
                confirm_retired(page, old)
                if errors:
                    raise ValueError(errors)
                result["profiles"][name] = {
                    "sources": captured,
                    "old_sources_released": switched + 1,
                    "page_errors": errors,
                }
                print(
                    name,
                    len(captured),
                    "films rendered, including",
                    sum(i["audio_bytes"] > 0 for i in captured),
                    "with audio",
                    flush=True,
                )
        browser.close()
    args.out.write_text(json.dumps(result, indent=2) + "\n")


if __name__ == "__main__":
    ap = argparse.ArgumentParser(description=__doc__)
    for n in ("app", "dist", "out"):
        ap.add_argument(n, type=Path)
    ap.add_argument("--chromium", default="/usr/bin/chromium")
    ap.add_argument(
        "--stills",
        type=Path,
        help="Capture actual browser bow at 0.10 and 1.10 seconds",
    )
    run(ap.parse_args())
