"""Inspect a built first-visit studio containing the calibrated Isol Haru test take."""

import argparse
import json
import sys
from pathlib import Path
from urllib.parse import unquote, urlsplit

from playwright.sync_api import sync_playwright

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "motion60"))
from bow2d import CLOCK


def measure(browser, dist, actor):
    page = browser.new_page(
        viewport={"width": 1280, "height": 860}, reduced_motion="no-preference"
    )
    errors = []
    page.on("pageerror", lambda error: errors.append(str(error)))

    def respond(route):
        relative = unquote(urlsplit(route.request.url).path).lstrip("/") or "index.html"
        path = dist / relative
        if path.is_file():
            route.fulfill(path=path)
        else:
            route.fulfill(status=404)

    page.route("**/*", respond)
    page.add_init_script(f"({CLOCK})()")
    page.goto("http://127.0.0.1:4456/", wait_until="domcontentloaded")
    picker = page.get_by_role("group", name="2D 캐릭터 선택")
    picker.locator(f'button[data-character="{actor}"]').evaluate("b => b.click()")
    svg = page.locator(f'#studio-preview svg[data-character="{actor}"]')
    svg.locator('[data-testid="avatar-character"]').wait_for(state="attached")
    page.evaluate("Array.from({length:30},bowClock)")
    page.locator('#studio-preview [data-motion="bow"]').evaluate("b => b.click()")
    svg.locator('[data-gesture="bow"]').wait_for(state="attached")
    frames = [12, 72, 150, 180, 225]
    previous, values = 0, []
    for frame in frames:
        page.evaluate("count => Array.from({length:count},bowClock)", frame - previous)
        values.append(
            svg.evaluate("""e => ({
                head: parseFloat(e.style.getPropertyValue('--bow-head')),
                body: parseFloat(e.style.getPropertyValue('--bow-hinge'))
            })""")
        )
        previous = frame
    page.close()
    assert not errors, errors
    return {"framesAt60Hz": frames, "renderedAngles": values}


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("dist", type=Path)
    parser.add_argument("output", type=Path)
    parser.add_argument("--chromium", default="/usr/bin/chromium")
    args = parser.parse_args()
    with sync_playwright() as pw:
        browser = pw.chromium.launch(executable_path=args.chromium)
        results = {
            a: measure(browser, args.dist, a) for a in ("isol", "hana", "seorin")
        }
        browser.close()
    isol = results["isol"]["renderedAngles"]
    assert isol[2]["head"] > 28 and isol[2]["body"] > 18, isol
    assert isol[-1] == {"head": 0, "body": 0}, isol
    for actor in ("hana", "seorin"):
        standard = results[actor]["renderedAngles"]
        assert standard[1]["body"] > 10 and standard[2]["body"] < 0.1, (actor, standard)
    args.output.write_text(json.dumps(results, ensure_ascii=False, indent=2) + "\n")
