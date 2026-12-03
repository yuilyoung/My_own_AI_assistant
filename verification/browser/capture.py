"""Capture actual native bow frames at identical times on desktop and a Pixel 7."""

import argparse
import json
import os
import secrets
import sys
import tempfile
from pathlib import Path

from playwright.sync_api import sync_playwright

parser = argparse.ArgumentParser(description=__doc__)
parser.add_argument("mode", choices=("before", "after"))
parser.add_argument("dist", type=Path)
parser.add_argument("--app", type=Path, default=Path(os.getenv("APP", Path.cwd())))
parser.add_argument("--browser", default=os.getenv("SMOKE_BROWSER_EXECUTABLE", "/usr/bin/chromium"))
args = parser.parse_args()
sys.path[:0] = [str(args.app / "scripts"), str(args.app / "services")]
from cast_voice_smoke import loopback_server
from gateway.api import create_app
from gateway.config import Settings

out = Path(__file__).resolve().parent / args.mode
out.mkdir(parents=True, exist_ok=True)
actors = ("hana", "isol", "seorin", "doyun", "jihu", "hyeonu")
with (
    tempfile.TemporaryDirectory() as tmp,
    loopback_server(
        lambda port: create_app(
            Settings(
                port=port,
                token=secrets.token_urlsafe(28),
                data_dir=Path(tmp),
                web_dir=args.dist.resolve(),
            )
        )
    ) as base,
    sync_playwright() as pw,
):
    browser = pw.chromium.launch(executable_path=args.browser)
    for device, profile in (
        ("desktop", {"viewport": {"width": 1320, "height": 980}}),
        ("mobile", pw.devices["Pixel 7"]),
    ):
        context = browser.new_context(**{**profile, "device_scale_factor": 1})
        page = context.new_page()
        page.goto(base, wait_until="networkidle")
        gallery = page.locator(".cast-grid-3d")
        gallery.evaluate('g => Promise.all([...g.querySelectorAll("img")].map(i=>i.decode()))')
        gallery.screenshot(path=out / f"{device}-cards.png")
        metadata = {}
        for actor in actors:
            gallery.locator(f'[data-character="{actor}"]').click()
            stage = page.locator("#studio-preview .studio-stage")
            surface = stage.locator("video:not([data-gesture-return])")
            page.wait_for_function("v => v.readyState >= 2 && v.loop", arg=surface.element_handle())
            page.get_by_role("button", name="인사하기", exact=True).click()
            page.wait_for_function("v=>!v.loop && v.readyState>=2", arg=surface.element_handle())
            stage.evaluate("e => e.scrollIntoView({block:'start'})")
            samples = []
            for seconds in (0.1, 1.1):
                surface.evaluate(
                    """(v,t) => new Promise(resolve=>{
                  v.pause(); v.addEventListener('seeked',resolve,{once:true}); v.currentTime=t;
                })""",
                    seconds,
                )
                actual, source = surface.evaluate("v=>[v.currentTime,v.currentSrc]")
                assert abs(actual - seconds) < 1 / 30, (actor, seconds, actual)
                samples.append({"seconds": actual, "source": source.rsplit("/", 1)[-1]})
                suffix = actor if device == "desktop" else f"mobile-{actor}"
                page.screenshot(
                    path=out / f"{suffix}-{round(seconds * 10)}.png", clip=stage.bounding_box()
                )
                if device == "mobile" and actor == "isol" and seconds == 1.1:
                    page.locator("#studio-preview").evaluate("p=>p.scrollIntoView({block:'start'})")
                    page.screenshot(path=out / "mobile-preview.png")
            metadata[actor] = samples
            print(args.mode, device, actor, samples, flush=True)
        (out / f"{device}.json").write_text(json.dumps(metadata, indent=2) + "\n")
        context.close()
    browser.close()
