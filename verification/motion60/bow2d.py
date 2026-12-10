"""Capture matched app bows in Chromium and measure their painted 2D joints."""

import argparse
import json
import math
from functools import partial
from http.server import SimpleHTTPRequestHandler, ThreadingHTTPServer
from itertools import pairwise
from pathlib import Path
from threading import Thread

from playwright.sync_api import sync_playwright

# Chin and collar landmarks registered to each original painting. Convert the
# art coordinates through the same fixed scale/offset as the stage composition.
LANDMARKS = {
    "hana": ((57, 5, 0.24046875), (515, 478), (535.5, 611.5)),
    "isol": ((42, 4, 0.46 / 1.81), (552, 516), (574, 669.5)),
    "seorin": ((62, 6, 354 / 1536), (537, 352), (549, 476.5)),
}
PHASES = (0, 29, 63, 99, 156)
FRAME_COUNT = 157
CLOCK = """() => {
  let now=10000, serial=0;
  const callbacks=new Map();
  window.requestAnimationFrame=cb=>{callbacks.set(++serial,cb); return serial};
  window.cancelAnimationFrame=id=>callbacks.delete(id);
  window.bowClock=()=>{
    const pending=[...callbacks.values()];
    callbacks.clear(); now+=1000/60; for (const cb of pending) cb(now);
  };
}"""
MEASURE = """(svg, {chin, collar}) => {
  const inverse=svg.getScreenCTM().inverse();
  const torso=svg.querySelector('.narration__torso');
  const head=svg.querySelector('.avatar-panel__head'), neck=head.parentElement;
  const costume=svg.querySelector('.narration__rest-outfit');
  const pivot=node=>getComputedStyle(node).transformOrigin.split(' ').map(parseFloat);
  function mark(node,point) {
    const p=new DOMPoint(...point).matrixTransform(node.getScreenCTM()).matrixTransform(inverse);
    return [p.x,p.y].map(x=>+x.toFixed(3));
  }
  const bands=[...head.querySelectorAll('.narration__skull-crown,.narration__skull-band')];
  const band=svg.hasAttribute('data-standing-bow') && bands.filter(n=>pivot(n)[1]<=chin[1]).at(-1);
  const value=key=>parseFloat(svg.style.getPropertyValue('--'+key))||0;
  return {
    head:value('bow-head'), torso:value('bow-hinge'),
    base:mark(torso,pivot(neck)), joint:mark(neck,pivot(neck)),
    chin:mark(band||head,chin), collar:mark(costume,collar)
  };
}"""


class QuietHandler(SimpleHTTPRequestHandler):
    def log_message(self, *args):
        pass


def summary(frames):
    result = {}
    for prop, key in (("head", "bow-head"), ("torso", "bow-hinge")):
        values = [f[prop] for f in frames]
        peak = max(values)
        if peak <= 0:
            raise ValueError("The selected actor did not bow")
        half = [i for i, v in enumerate(values) if v >= peak / 2]
        steps = [b - a for a, b in pairwise(values)]
        third = [a - 2 * b + c for a, b, c in zip(steps, steps[1:], steps[2:])]
        result[key] = {
            "peak": round(peak, 4),
            "down_50pct": half[0],
            "up_50pct": half[-1],
            "max_step_deg": round(max(map(abs, steps)), 4),
            "rms_third_difference": round(
                math.sqrt(sum(v * v for v in third) / len(third)), 5
            ),
        }
    result["attachment_error"] = round(
        max(math.dist(f["base"], f["joint"]) for f in frames), 4
    )
    gap = [math.dist(f["chin"], f["collar"]) for f in frames]
    result["projected_chin_collar_range"] = [round(min(gap), 3), round(max(gap), 3)]
    return result


def capture(browser, url, actor, folder):
    folder.mkdir(parents=True, exist_ok=True)
    page = browser.new_page(
        viewport={"width": 1190, "height": 840}, device_scale_factor=2
    )
    page.add_init_script(f"({CLOCK})()")
    (dx, dy, scale), chin, collar = LANDMARKS[actor]
    points = {
        name: [dx + x * scale, dy + y * scale]
        for name, (x, y) in (("chin", chin), ("collar", collar))
    }
    try:
        page.goto(url, wait_until="domcontentloaded")
        page.get_by_role("group", name="2D 캐릭터 선택").locator(
            f"button[data-character={actor}]"
        ).evaluate("b=>b.click()")
        svg = page.locator(f"#studio-preview svg[data-character={actor}]")
        svg.locator("[data-testid=avatar-character]").wait_for(state="attached")
        svg.evaluate(
            "e=>{e.scrollIntoView({block:'center',behavior:'instant'});e.blur()}"
        )
        page.evaluate("document.fonts.ready")
        for _ in range(30):
            page.evaluate("window.bowClock()")
        page.locator("#studio-preview [data-motion=bow]").evaluate("b=>b.click()")
        frames = []
        for frame in range(FRAME_COUNT):
            if frame:
                page.evaluate("window.bowClock()")
            frames.append(svg.evaluate(MEASURE, points))
            if frame in PHASES:
                page.screenshot(
                    path=folder / f"{frame:03}.png", clip=svg.bounding_box()
                )
        return summary(frames)
    finally:
        page.close()


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("baseline_dist", type=Path)
    parser.add_argument("candidate_dist", type=Path)
    parser.add_argument("output", type=Path)
    parser.add_argument(
        "--chromium", help="system Chromium executable (defaults to Playwright's)"
    )
    args = parser.parse_args()
    results = {actor: {} for actor in LANDMARKS}
    with sync_playwright() as playwright:
        browser = playwright.chromium.launch(executable_path=args.chromium)
        try:
            for label, dist in (
                ("old2d", args.baseline_dist),
                ("new2d", args.candidate_dist),
            ):
                if not (dist / "index.html").is_file():
                    raise FileNotFoundError(dist / "index.html")
                handler = partial(QuietHandler, directory=str(dist.resolve()))
                with ThreadingHTTPServer(("127.0.0.1", 0), handler) as server:
                    Thread(target=server.serve_forever, daemon=True).start()
                    try:
                        for actor in LANDMARKS:
                            results[actor][label] = capture(
                                browser,
                                f"http://127.0.0.1:{server.server_port}",
                                actor,
                                args.output / label / actor,
                            )
                    finally:
                        server.shutdown()
        finally:
            browser.close()
    (args.output / "2d-bow-tracking.json").write_text(
        json.dumps(results, indent=2) + "\n"
    )


if __name__ == "__main__":
    main()
