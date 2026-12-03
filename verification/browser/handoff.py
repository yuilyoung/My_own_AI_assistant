import argparse
import io
import json
import os
import secrets
import sys
import tempfile
from pathlib import Path

import numpy as np
from PIL import Image
from playwright.sync_api import expect, sync_playwright

repo = Path(os.getenv("APP", Path.cwd()))
sys.path[:0] = [str(repo / "scripts"), str(repo / "services")]
from avatar_studio_smoke import verify_native_video
from cast_voice_smoke import loopback_server
from gateway.api import create_app
from gateway.config import Settings

args = argparse.ArgumentParser()
args.add_argument("dist", type=Path)
args.add_argument("mode")
args = args.parse_args()
out = Path(__file__).resolve().parent / args.mode
out.mkdir(exist_ok=True)


def portrait(stage, name):
    # The pose crop excludes the idle player button and card outlines.
    image = Image.open(io.BytesIO(stage.screenshot())).convert("RGB")
    image.save(out / (name + ".png"))
    w, h = image.size
    return np.asarray(
        image.crop((int(w * 0.24), int(h * 0.12), int(w * 0.77), int(h * 0.91))), dtype=float
    )


with (
    tempfile.TemporaryDirectory() as tmp,
    loopback_server(
        lambda p: create_app(
            Settings(port=p, token=secrets.token_urlsafe(32), data_dir=Path(tmp), web_dir=args.dist)
        )
    ) as base,
    sync_playwright() as pw,
):
    browser = pw.chromium.launch(
        executable_path=os.getenv("SMOKE_BROWSER_EXECUTABLE", "/usr/bin/chromium"),
        args=["--no-sandbox"],
    )
    all_results = []
    for mobile in (False, True):
        context = (
            browser.new_context(
                **(
                    pw.devices["Pixel 7"]
                    if mobile
                    else {"viewport": {"width": 1150, "height": 920}}
                ),
                device_scale_factor=1,
            )
            if not mobile
            else browser.new_context(**{**pw.devices["Pixel 7"], "device_scale_factor": 1})
        )
        page = context.new_page()
        page.goto(base)
        stage = page.locator("#studio-preview .cast-video-stage")
        verify_native_video(page, stage).dispose()
        page.get_by_role("button", name="인사하기", exact=True).click()
        v = verify_native_video(page, stage, loop=False)
        v.evaluate(
            """v => new Promise(resolve=>{ v.pause(); v.addEventListener('seeked',resolve,{once:true}); v.currentTime=1.1 })"""
        )
        device = "mobile" if mobile else "desktop"
        old = portrait(stage, device + "-handoff-outgoing")
        pending = []
        page.route("**/idle-*.mp4", lambda route: pending.append(route))
        page.get_by_role("button", name="재생 중지", exact=True).click()
        expect(stage.locator("video")).to_have_attribute("loop", "")
        page.wait_for_timeout(150)
        state = v.evaluate("e => [!e.isConnected,e.paused,e.getAttribute('src')]")
        assert state == [True, True, None], state
        held = portrait(stage, device + "-handoff-loading")
        assert pending
        for route in pending:
            route.continue_()
        page.unroute("**/idle-*.mp4")
        verify_native_video(page, stage).dispose()
        idle = portrait(stage, device + "-handoff-ready")
        result = {
            "device": device,
            "oldPlayerReleased": True,
            "outgoingLoadingMAD": float(np.abs(old - held).mean()),
            "loadingReadyMAD": float(np.abs(held - idle).mean()),
            "outgoingReadyMAD": float(np.abs(old - idle).mean()),
        }
        print(result, flush=True)
        all_results.append(result)
        context.close()
    browser.close()
    (out / "handoff.json").write_text(json.dumps(all_results, indent=2))
