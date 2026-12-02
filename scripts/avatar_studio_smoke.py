"""Exercise the local production 3D studio in desktop and mobile Chromium.

Build apps/web first and install Playwright and Chromium. Pass --sheet or
--side-sheet to save front and angled desktop comparisons of the six models.
"""

import argparse
import base64
import hashlib
import html
import json
import os
import re
import secrets
import struct
import sys
import tempfile
from pathlib import Path
from urllib.parse import urlparse

from cast_voice_smoke import loopback_server

ROOT = Path(__file__).resolve().parents[1]
CAST = {
    "hana": "하나",
    "isol": "이솔",
    "seorin": "서린",
    "doyun": "도윤",
    "jihu": "지후",
    "hyeonu": "현우",
}
SAMPLES = {
    "greeting": "인사말 듣기",
    "intro": "자기소개 듣기",
    "dialogue": "대화 샘플 듣기",
}


def verify_glb(response, character):
    assert response.ok, (response.status, response.url)
    assert Path(urlparse(response.url).path).name.startswith(character + "-"), response.url
    body = response.body()
    assert body[:12] == struct.pack("<4sII", b"glTF", 2, len(body)), response.url
    length, kind = struct.unpack_from("<I4s", body, 12)
    assert kind == b"JSON", response.url
    gltf = json.loads(body[20 : 20 + length])
    assert gltf["meshes"] and any(mesh.get("primitives") for mesh in gltf["meshes"]), response.url
    return hashlib.sha256(body).hexdigest()


def wait_for_frames(page, canvas, character):
    first_frame = int(canvas.get_attribute("data-rendered-frames"))
    page.wait_for_function(
        """({character, firstFrame}) => {
          const canvas = document.querySelector(`#studio-preview canvas[data-character="${character}"]`);
          return Number(canvas?.dataset.renderedFrames) >= firstFrame + 3;
        }""",
        arg={"character": character, "firstFrame": first_frame},
    )


def wait_for_canvas(page, character):
    from playwright.sync_api import expect

    canvas = page.locator(f'#studio-preview canvas[data-character="{character}"]')
    expect(canvas).to_be_visible()
    expect(canvas).to_have_attribute("data-ready", "true", timeout=20000)
    expect(canvas).to_have_attribute("data-mesh-count", re.compile(r"^[1-9]\d*$"))
    expect(canvas).to_have_attribute("data-texture-count", re.compile(r"^[1-9]\d*$"))
    canvas.evaluate("canvas => canvas.scrollIntoView({block: 'center'})")
    bounds = canvas.bounding_box()
    width = page.evaluate("document.documentElement.clientWidth")
    assert bounds and bounds["height"] >= 200 and bounds["width"] >= 200, bounds
    assert bounds["x"] >= -1 and bounds["x"] + bounds["width"] <= width + 1, (bounds, width)
    wait_for_frames(page, canvas, character)
    return canvas


def capture_canvas(page, canvas):
    bounds = canvas.bounding_box()
    assert bounds is not None, "The rendered canvas disappeared before capture"
    return page.screenshot(clip=bounds)


def turn_model(page, canvas, cdp, character, mobile):
    from playwright.sync_api import expect

    expect(canvas).to_have_attribute("data-camera-yaw", "3.0")
    if mobile:
        bounds = canvas.bounding_box()
        assert bounds is not None, "The rendered canvas disappeared before orbit"
        x = bounds["x"] + bounds["width"] * 0.8
        y = bounds["y"] + bounds["height"] * 0.5
        cdp.send(
            "Input.dispatchTouchEvent", {"type": "touchStart", "touchPoints": [{"x": x, "y": y}]}
        )
        for shift in (0.08, 0.2, 0.34):
            position = {"x": x - bounds["width"] * shift, "y": y}
            cdp.send("Input.dispatchTouchEvent", {"type": "touchMove", "touchPoints": [position]})
        cdp.send("Input.dispatchTouchEvent", {"type": "touchEnd", "touchPoints": []})
    else:
        canvas.focus()
        for _ in range(3):
            page.keyboard.press("ArrowRight")
    yaw = float(canvas.get_attribute("data-camera-yaw"))
    assert 20 < yaw <= 28, yaw
    wait_for_frames(page, canvas, character)
    picture = capture_canvas(page, canvas)
    canvas.press("Home")
    expect(canvas).to_have_attribute("data-camera-yaw", "3.0")
    return picture


def save_sheet(context, pictures, output, *, angled=False):
    tiles = "".join(
        f'<figure><img src="data:image/png;base64,{base64.b64encode(picture).decode()}">'
        f"<figcaption>{html.escape(CAST[character])}</figcaption></figure>"
        for character, picture in pictures.items()
    )
    comparison = context.new_page()
    comparison.set_viewport_size({"width": 1280, "height": 1020})
    title = "3D 캐릭터 옆모습" if angled else "3D 캐릭터"
    comparison.set_content(
        """<!doctype html><html lang="ko"><meta charset="utf-8">
        <title>3D 캐릭터</title><style>
        body { margin: 0; padding: 28px; color: #342620; background: #f7f1eb;
               font-family: system-ui, sans-serif; }
        h1 { margin: 0 0 18px; font-size: 28px; }
        main { display: grid; grid-template-columns: repeat(3, 1fr); gap: 16px; }
        figure { background: #fffaf4; margin: 0; border-radius: 14px; overflow: hidden; }
        img { width: 100%; height: 390px; object-fit: contain; display: block; }
        figcaption { text-align: center; font-size: 19px; padding: 12px; }
        </style>"""
        f"<h1>{title}</h1><main>{tiles}</main>"
    )
    comparison.evaluate("Promise.all([...document.images].map(image => image.decode()))")
    comparison.screenshot(path=output, full_page=True)
    comparison.close()


def check_studio(browser, base, profile, sheet=None, side_sheet=None):
    from playwright.sync_api import expect

    context = browser.new_context(
        **(profile or {"viewport": {"width": 1024, "height": 768}, "device_scale_factor": 0.65})
    )
    page = context.new_page()
    page.add_init_script("""
      window.studioCspViolations = [];
      addEventListener('securitypolicyviolation', event => {
        window.studioCspViolations.push([event.violatedDirective, event.blockedURI]);
      });
    """)
    errors, sources, closed, disconnected, glbs = [], [], set(), set(), {}
    page.on("pageerror", lambda error: errors.append(str(error)))

    def record_glb(response):
        filename = Path(urlparse(response.url).path).name
        if filename.endswith(".glb"):
            character = filename.split("-", 1)[0]
            if character in CAST:
                glbs[character] = response

    page.on("response", record_glb)
    audio = context.new_cdp_session(page)

    def record_source(event):
        node = event["node"]
        if node["nodeType"] == "AudioBufferSource":
            sources.append((node["nodeId"], node["contextId"]))

    def record_closed(event):
        state = event["context"]
        if state["contextState"] == "closed":
            closed.add(state["contextId"])

    audio.on("WebAudio.audioNodeCreated", record_source)
    audio.on("WebAudio.contextChanged", record_closed)
    audio.on("WebAudio.nodesDisconnected", lambda event: disconnected.add(event["sourceId"]))
    audio.send("WebAudio.enable")
    landing = page.goto(base + "/#characters", wait_until="domcontentloaded")
    assert landing.ok and landing.headers.get("content-security-policy"), landing.headers
    assert page.evaluate("Array.isArray(window.studioCspViolations)")
    page.get_by_role("button", name="3D 캐릭터", exact=True).click(timeout=10000)
    cast = page.get_by_role("group", name="3D 캐릭터 선택", exact=True)
    expect(cast.get_by_role("button")).to_have_count(len(CAST))
    preview = page.locator("#studio-preview")
    stop = preview.get_by_role("button", name="재생 중지", exact=True)

    def stop_and_check(source):
        expect(stop).to_have_count(0)
        audio.send("Runtime.evaluate", {"expression": "0"})
        assert source[0] in disconnected or source[1] in closed, "Previous audio remains connected"

    def play_sample(canvas, character, sample, next_character=None, *, wave=False):
        prior_sources = len(sources)
        # Interrupt on the same paint that proves native playback animated the model.
        # Software WebGL and the audio device can advance at very different rates.
        interruption = canvas.evaluate_handle(
            """(canvas, {nextCharacter, wave}) => ({ result: new Promise(resolve => {
              const deadline = performance.now() + 30000;
              function test() {
                const stop = [...document.querySelectorAll('#studio-preview button')]
                  .find(button => button.textContent.trim() === '재생 중지');
                const {mouthOpen, gesture, armLift} = canvas.dataset;
                if (stop && Number(mouthOpen) > 0.02 &&
                    (!wave || (gesture === 'greeting' && Number(armLift) > 0.02))) {
                  const target = nextCharacter
                    ? document.querySelector(`.cast-grid-3d button[data-character="${nextCharacter}"]`)
                    : stop;
                  target?.click();
                  resolve(Boolean(target));
                } else if (performance.now() < deadline) {
                  requestAnimationFrame(test);
                } else {
                  resolve(false);
                }
              }
              requestAnimationFrame(test);
            }) })""",
            {"nextCharacter": next_character, "wave": wave},
        )
        with page.expect_response(
            lambda response: Path(urlparse(response.url).path).suffix in {".mp3", ".wav", ".ogg"}
        ) as request:
            preview.get_by_role("button", name=SAMPLES[sample], exact=True).click()
        response = request.value
        clip = response.body()
        assert response.ok and len(clip) > 1000, response.url
        filename = Path(urlparse(response.url).path).name
        assert filename.startswith(f"{character}-{sample}-"), response.url
        assert interruption.evaluate("watch => watch.result"), (
            f"{character} {sample} did not animate during playback"
        )
        interruption.dispose()
        assert len(sources) > prior_sources, (
            f"{character} {sample} did not create a native audio source"
        )
        stop_and_check(sources[-1])
        return hashlib.sha256(clip).hexdigest()

    models, pictures, side_views, voice_clips = set(), {}, {}, set()
    characters = tuple(CAST)
    cast.locator(f'button[data-character="{characters[0]}"]').click()
    previous_canvas = None
    neutral = re.compile(r"^0(?:\.0+)?$")
    for index, (character, name) in enumerate(CAST.items()):
        option = cast.locator(f'button[data-character="{character}"]')
        expect(option).to_have_accessible_name(re.compile(name))
        expect(option).to_have_attribute("aria-pressed", "true")
        if previous_canvas:
            expect(previous_canvas).to_have_count(0)
        canvas = wait_for_canvas(page, character)
        assert character in glbs, f"{character} did not request a registered GLB"
        models.add(verify_glb(glbs[character], character))
        expect(canvas).to_have_attribute("data-gesture", "idle")
        expect(canvas).to_have_attribute("data-mouth-open", neutral)
        expect(canvas).to_have_attribute("data-arm-lift", neutral)
        if character == "hana":
            pictures[character] = capture_canvas(page, canvas)
            wait_for_frames(page, canvas, character)
            assert capture_canvas(page, canvas) != pictures[character], (
                "The idle canvas pixels stayed unchanged"
            )
        if sheet or side_sheet:
            page.emulate_media(reduced_motion="reduce")
            wait_for_frames(page, canvas, character)
            pictures[character] = capture_canvas(page, canvas)
        if side_sheet or character == "hana":
            side_views[character] = turn_model(page, canvas, audio, character, bool(profile))
            assert side_views[character] != pictures.get(character), (
                "The angle did not change the pixels"
            )
        if sheet or side_sheet:
            page.emulate_media(reduced_motion="no-preference")
        for sample in ("intro", "dialogue"):
            voice_clips.add(play_sample(canvas, character, sample))
            expect(canvas).to_have_attribute("data-gesture", "idle")
            expect(canvas).to_have_attribute("data-mouth-open", neutral)
        following = characters[index + 1] if index + 1 < len(characters) else None
        voice_clips.add(
            play_sample(canvas, character, "greeting", following, wave=character == "hana")
        )
        previous_canvas = canvas

    expect(canvas).to_have_attribute("data-gesture", "idle")
    expect(canvas).to_have_attribute("data-mouth-open", neutral)
    assert len(models) == len(CAST), "Characters reuse the same GLB bytes"
    assert len(voice_clips) == len(CAST) * len(SAMPLES), (
        "Speech samples reuse the same encoded audio"
    )
    assert cast.locator("img").evaluate_all(
        "images => images.every(image => image.complete && image.naturalWidth > 0)"
    ), "A cast card failed to load its portrait"
    assert not errors, errors
    violations = page.evaluate("window.studioCspViolations")
    assert violations == [], violations
    if sheet:
        assert len(set(pictures.values())) == len(CAST), "Characters render the same pixels"
        save_sheet(context, pictures, sheet)
    if side_sheet:
        save_sheet(context, side_views, side_sheet, angled=True)
    print(
        f"3D studio verified on {'mobile' if profile else 'desktop'}: "
        f"{len(models)} GLBs and {len(voice_clips)} speech clips"
    )
    context.close()


def main():
    from playwright.sync_api import sync_playwright

    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--dist", type=Path, default=ROOT / "apps/web/dist")
    parser.add_argument("--sheet", type=Path)
    parser.add_argument("--side-sheet", type=Path)
    args = parser.parse_args()
    if not (args.dist / "index.html").is_file():
        parser.error("Build apps/web first")
    sys.path.insert(0, str(ROOT / "services"))
    from gateway.api import create_app
    from gateway.config import Settings

    with tempfile.TemporaryDirectory() as data:
        token = secrets.token_urlsafe(32)

        def make_gateway(port):
            return create_app(
                Settings(port=port, token=token, data_dir=Path(data), web_dir=args.dist.resolve())
            )

        with loopback_server(make_gateway) as base, sync_playwright() as playwright:
            browser = playwright.chromium.launch(
                executable_path=os.getenv("SMOKE_BROWSER_EXECUTABLE"),
                args=[
                    "--enable-unsafe-swiftshader",
                    "--use-angle=swiftshader-webgl",
                    "--disable-gpu-compositing",
                ],
            )
            check_studio(browser, base, {}, args.sheet, args.side_sheet)
            mobile = {**playwright.devices["Pixel 7"], "device_scale_factor": 0.65}
            check_studio(browser, base, mobile)
            browser.close()


if __name__ == "__main__":
    main()
