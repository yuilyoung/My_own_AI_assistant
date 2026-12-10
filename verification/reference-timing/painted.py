"""Capture matching 60 Hz tilt frames from the old and new studio builds."""

import argparse
import json
import sys
from functools import partial
from http.server import ThreadingHTTPServer
from pathlib import Path
from threading import Thread

from playwright.sync_api import sync_playwright

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "motion60"))
from bow2d import CLOCK, QuietHandler


def capture(browser, url, actor, output):
    page = browser.new_page(
        viewport={"width": 1190, "height": 840}, device_scale_factor=2
    )
    page.add_init_script(f"({CLOCK})()")
    try:
        page.goto(url, wait_until="domcontentloaded")
        page.get_by_role("group", name="2D 캐릭터 선택").locator(
            f"button[data-character={actor}]"
        ).evaluate("b=>b.click()")
        svg = page.locator(f"#studio-preview svg[data-character={actor}]")
        svg.locator("[data-testid=avatar-character]").wait_for(state="attached")
        svg.evaluate("e=>e.scrollIntoView({block:'center',behavior:'instant'})")
        page.evaluate("document.fonts.ready")
        page.evaluate("Array.from({length:30},bowClock)")
        page.locator("#studio-preview [data-motion=tilt]").evaluate("b=>b.click()")
        samples = {}
        for frame in range(95):
            if frame:
                page.evaluate("bowClock()")
            if frame in (0, 21, 39, 54, 78, 94):
                samples[frame] = svg.evaluate(
                    """s=>Object.fromEntries(['head-angle','torso-angle'].map(k=>[k,parseFloat(s.style.getPropertyValue('--'+k))]))"""
                )
                if output:
                    output.mkdir(exist_ok=True, parents=True)
                    page.screenshot(
                        path=output / f"{actor}-{frame}.png", clip=svg.bounding_box()
                    )
        return samples
    finally:
        page.close()


def main():
    p = argparse.ArgumentParser(description=__doc__)
    for name in ("baseline", "candidate", "output"):
        p.add_argument(name, type=Path)
    p.add_argument("--images", type=Path)
    p.add_argument("--chromium")
    args = p.parse_args()
    result = {}
    with sync_playwright() as pw:
        browser = pw.chromium.launch(executable_path=args.chromium)
        for key, folder in (("before", args.baseline), ("after", args.candidate)):
            with ThreadingHTTPServer(
                ("127.0.0.1", 0), partial(QuietHandler, directory=str(folder))
            ) as server:
                Thread(target=server.serve_forever, daemon=True).start()
                try:
                    result[key] = {
                        actor: capture(
                            browser,
                            f"http://127.0.0.1:{server.server_port}",
                            actor,
                            args.images / key if args.images else None,
                        )
                        for actor in ("hana", "isol", "seorin")
                    }
                finally:
                    server.shutdown()
        browser.close()
    for actor in result["after"]:
        if result["before"][actor] == result["after"][actor]:
            raise ValueError(f"No visible change in the {actor} tilt")
    args.output.write_text(json.dumps(result, indent=2) + "\n")


if __name__ == "__main__":
    main()
