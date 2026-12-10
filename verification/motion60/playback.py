"""Measure foreground native film presentation from the built application."""

import argparse
import json
import os
import re
import secrets
import sys
import tempfile
from contextlib import nullcontext
from datetime import UTC, datetime
from pathlib import Path

from playwright.sync_api import Error, sync_playwright

ap = argparse.ArgumentParser(description=__doc__)
ap.add_argument(
    "--app",
    type=Path,
    default=Path.cwd(),
    help="Application checkout for gateway and smoke server",
)
ap.add_argument("--dist", type=Path, required=True)
ap.add_argument("--url")
ap.add_argument("--json", type=Path, required=True)
args = ap.parse_args()
root = args.app.resolve()
sys.path[:0] = [str(root / "scripts"), str(root / "services")]
from cast_voice_smoke import loopback_server
from gateway.api import create_app
from gateway.config import Settings

actors = ["hana", "isol", "seorin", "doyun", "jihu", "hyeonu"]
result = {"at": datetime.now(UTC).isoformat(), "samples": []}
dist = args.dist.resolve()
entry = re.search(r'<script[^>]+src="([^"]+)"', (dist / "index.html").read_text())[1]
result["expected_script"] = entry
ok = True
try:
    with tempfile.TemporaryDirectory() as data, sync_playwright() as pw:

        def app(port):
            return create_app(
                Settings(
                    port=port,
                    token=secrets.token_urlsafe(48),
                    data_dir=Path(data),
                    web_dir=dist,
                )
            )

        with nullcontext(args.url) if args.url else loopback_server(app) as url:
            proxy_settings = (
                {"server": os.environ["HTTPS_PROXY"]}
                if args.url and os.getenv("HTTPS_PROXY")
                else None
            )
            browser = pw.chromium.launch(
                executable_path="/usr/bin/chromium",
                headless=True,
                args=["--enable-automation"],
                proxy=proxy_settings,
            )
            protocol = browser.new_browser_cdp_session()
            flags = protocol.send("Browser.getBrowserCommandLine")["arguments"]
            result["environment"] = {
                "chromium_version": browser.version,
                "executable": "/usr/bin/chromium",
                "headless": True,
                "launch_flags": [
                    f
                    for f in flags
                    if f.startswith("--")
                    and not f.startswith(
                        ("--user-data-dir", "--proxy-server", "--proxy-bypass-list")
                    )
                ],
                "profiles": {},
            }
            protocol.detach()
            for device, profile in [
                ("desktop", {"viewport": {"width": 1365, "height": 900}}),
                ("mobile", pw.devices["Pixel 7"]),
            ]:
                with browser.new_context(**profile) as context:
                    page = context.new_page()
                    result["environment"]["profiles"][device] = (
                        page.evaluate("""() => ({ua:navigator.userAgent,
                        width:innerWidth,height:innerHeight,dpr:devicePixelRatio,touch_points:navigator.maxTouchPoints})""")
                    )
                    response = page.goto(
                        url, wait_until="domcontentloaded", timeout=30000
                    )
                    sources = page.locator("script[src]").evaluate_all(
                        "items => items.map(x => new URL(x.src).pathname)"
                    )
                    result.setdefault("documents", []).append(
                        {
                            "device": device,
                            "status": response.status,
                            "scripts": sources,
                        }
                    )
                    if response.status != 200 or entry not in sources:
                        raise ValueError(
                            f"Served release differs from expected entry {entry}"
                        )
                    old = None
                    for actor in actors:
                        page.locator(
                            f'.cast-grid-3d [data-character="{actor}"]'
                        ).click()
                        if old is not None:
                            state = old.evaluate(
                                "v=>({paused:v.paused,detached:!v.isConnected,released:!v.getAttribute('src')})"
                            )
                            assert all(state.values()), (device, actor, state)
                            result.setdefault("switches", []).append(
                                dict(device=device, arrived=actor, **state)
                            )
                            old.dispose()
                        for sample, label in [
                            ("greeting", "인사말 듣기"),
                            ("intro", "자기소개 듣기"),
                            ("dialogue", "대화 샘플 듣기"),
                        ]:
                            page.locator("#studio-preview").get_by_role(
                                "button", name=label, exact=True
                            ).click()
                            video = page.locator(
                                "#studio-preview .cast-video-stage video:not([data-gesture-return])"
                            )
                            page.wait_for_function(
                                "() => {const v=document.querySelector('#studio-preview .cast-video-stage video:not([data-gesture-return])');return v && v.readyState>=2 && !v.muted && v.currentTime>0.04;}",
                                timeout=12000,
                            )
                            stats = video.evaluate("""v=>new Promise((resolve,reject)=>{
                              const timeout=setTimeout(()=>reject(new Error('film stalled')),5500);
                              let first=0, startMeta, startQuality, n=0;
                              function frame(now,m){
                                if(n===0){first=now;startMeta=m;startQuality=v.getVideoPlaybackQuality();}
                                n++;
                                if(now-first<1250){v.requestVideoFrameCallback(frame);return}
                                clearTimeout(timeout);
                                const end=v.getVideoPlaybackQuality();
                                const elapsed=(now-first)/1000;
                                const displaySeconds=(m.expectedDisplayTime-startMeta.expectedDisplayTime)/1000;
                                const submitted=m.presentedFrames-startMeta.presentedFrames;
                                const total=end.totalVideoFrames-startQuality.totalVideoFrames;
                                const dropped=end.droppedVideoFrames-startQuality.droppedVideoFrames;
                                resolve({elapsed:+elapsed.toFixed(4), callbacks:n, presented_hz:+((n-1)/elapsed).toFixed(2),
                                  first_presented:startMeta.presentedFrames,last_presented:m.presentedFrames,
                                  first_expected_ms:+startMeta.expectedDisplayTime.toFixed(3),last_expected_ms:+m.expectedDisplayTime.toFixed(3),
                                  expected_display_seconds:+displaySeconds.toFixed(4), submitted, submitted_hz:+(submitted/displaySeconds).toFixed(2),
                                  unobserved_callbacks:submitted-(n-1), total, dropped,
                                  media_seconds:+(m.mediaTime-startMeta.mediaTime).toFixed(4), audio_bytes:v.webkitAudioDecodedByteCount,
                                  source:new URL(v.currentSrc).pathname.split("/").pop(), dimensions:[v.videoWidth,v.videoHeight]})}
                              v.requestVideoFrameCallback(frame)})""")
                            result["samples"].append(
                                dict(device=device, actor=actor, sample=sample, **stats)
                            )
                            if not stats["audio_bytes"] or stats["dimensions"] != [
                                384,
                                640,
                            ]:
                                raise ValueError((device, actor, sample, stats))
                        old = video.element_handle()
                    page.locator(
                        f'.cast-grid-3d [data-character="{actors[0]}"]'
                    ).click()
                    state = old.evaluate(
                        "v=>({paused:v.paused,detached:!v.isConnected,released:!v.getAttribute('src')})"
                    )
                    assert all(state.values()), (device, actors[0], state)
                    result.setdefault("switches", []).append(
                        dict(device=device, arrived=actors[0], **state)
                    )
                    old.dispose()
            browser.close()
except (AssertionError, ValueError, OSError, RuntimeError, Error) as e:
    result["error"] = str(e).split("Call log:")[0].strip()
    ok = False
args.json.write_text(json.dumps(result, indent=2, ensure_ascii=False) + "\n")
print(
    {k: v for k, v in result.items() if k != "samples"},
    "samples",
    len(result["samples"]),
    flush=True,
)
sys.exit(0 if ok else 1)
