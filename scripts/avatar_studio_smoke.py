"""Exercise the shipped cast studio in desktop and mobile Chromium.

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
from react_smoke import observe_playback, played_mp3_duration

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


FILM_ROOT = ROOT / "apps/web/src/cast-video"


def has_film(character):
    return (FILM_ROOT / character / "manifest.json").is_file()


def verify_native_video(page, stage, *, spoken=False, loop=True):
    from playwright.sync_api import expect

    video = stage.locator("video:not([data-gesture-return])")
    expect(video).to_be_visible()
    handle = video.element_handle()
    page.wait_for_function(
        """({video, spoken, loop}) => !video.paused && !video.ended && video.currentTime > 0.08
           && video.videoWidth > 0 && video.videoHeight > 0
           && video.getVideoPlaybackQuality().totalVideoFrames >= 2
           && (!spoken || video.webkitAudioDecodedByteCount > 0)
           && video.muted === !spoken && video.loop === loop && video.playsInline""",
        arg={"video": handle, "spoken": spoken, "loop": loop},
        timeout=15000,
    )
    return handle


def verify_video_bytes(page, handle, character, clip):
    url = handle.evaluate("video => video.currentSrc")
    response = page.request.get(url)
    try:
        assert response.ok, response.url
        content = response.body()
        assert content == (FILM_ROOT / character / f"{clip}.mp4").read_bytes(), (
            character,
            clip,
        )
    finally:
        response.dispose()
    return hashlib.sha256(content).hexdigest()


def check_gesture_interruption(page, preview, cast, actor):
    """A rapid replacement/Stop/actor change may not start delayed audio or leave a stale pose."""
    from playwright.sync_api import expect

    data = json.loads((ROOT / "apps/web/src/cast-returns.json").read_text())[actor]["bow"]
    fps = data["fps"]
    candidates = [
        i
        for i, j in enumerate(data["match"])
        if (j - i) / fps > 1 / 15 and (data["stop"][i] - j) / fps >= 0.3
    ]
    assert candidates, f"{actor}: no matching return segment to exercise"
    stage = preview.locator(".cast-video-stage")
    button = preview.get_by_role("button", name="재생 중지", exact=True)
    for next_action in ("sample", "stop", "reduce", "actor"):
        # Use the published 1.10-second bow comparison for the normal handoff.
        # The other cases exercise a seek from an earlier matching pose.
        frame = round(1.10 * fps) if next_action == "sample" else candidates[len(candidates) // 2]
        assert data["match"][frame] >= 0 and data["stop"][frame] > data["match"][frame]
        preview.get_by_role("button", name="인사하기", exact=True).click()
        outgoing = verify_native_video(page, stage, loop=False)
        page.wait_for_function(
            """({v, end}) => Array.from({length: v.buffered.length}, (_, i) => i)
              .some(i => v.buffered.start(i) <= v.currentTime && v.buffered.end(i) >= end)""",
            arg={"v": outgoing, "end": (data["stop"][frame] + 1) / fps},
        )
        outgoing.evaluate(
            """(v,time)=>new Promise(resolve=>{
          v.pause();
          v.addEventListener('seeked',resolve,{once:true});
          v.currentTime=time;
        })""",
            frame / fps,
        )
        pending = []
        page.route("**/intro-*.mp4", lambda route: pending.append(route))
        preview.get_by_role("button", name=SAMPLES["intro"], exact=True).click()
        # The first native player is paused while the same actor completes
        # the short silent gesture. Only one presented body layer is visible.
        incoming = stage.locator(":scope > video").element_handle()
        expect(stage.locator("video[data-gesture-return]")).to_have_count(1, timeout=1200)
        assert incoming.evaluate("v => v.paused && v.currentTime === 0")
        if next_action == "sample":
            preview.get_by_role("button", name=SAMPLES["dialogue"], exact=True).click()
        elif next_action == "stop":
            button.click()
        elif next_action == "reduce":
            page.emulate_media(reduced_motion="reduce")
            expect(stage.get_by_role("img", name="서린 전신")).to_be_visible()
            expect(button).to_have_count(0)
        else:
            cast.locator('button[data-character="hana"]').click()
        for route in pending:
            route.continue_()
        page.unroute("**/intro-*.mp4")
        page.wait_for_function(
            "v => !v.isConnected && v.paused && !v.hasAttribute('src')", arg=incoming
        )
        page.wait_for_function(
            "v => !v.isConnected && v.paused && !v.hasAttribute('src')", arg=outgoing
        )
        incoming.dispose()
        outgoing.dispose()
        if next_action == "reduce":
            expect(stage.locator("video")).to_have_count(0)
            expect(stage.locator(".cast-held-frame > *")).to_have_count(0)
            page.emulate_media(reduced_motion="no-preference")
        if next_action == "sample":
            verify_native_video(page, stage, spoken=True, loop=False).dispose()
            button.click()
        else:
            verify_native_video(page, stage).dispose()
        expect(stage.locator(".cast-held-frame > *")).to_have_count(0)
        if next_action == "actor":
            cast.locator(f'button[data-character="{actor}"]').click()
            verify_native_video(page, stage).dispose()

    # A browser without the decoded-frame callback must also release the held
    # pose when the new movie finishes preloading during the silent return.
    native = page.evaluate_handle("""() => {
      const proto = HTMLVideoElement.prototype;
      const descriptor = Object.getOwnPropertyDescriptor(proto, 'requestVideoFrameCallback');
      Object.defineProperty(proto, 'requestVideoFrameCallback', {value: undefined, configurable: true});
      return () => {
        if (descriptor) Object.defineProperty(proto, 'requestVideoFrameCallback', descriptor);
        else delete proto.requestVideoFrameCallback;
      };
    }""")
    try:
        # The mounted idle has already queued a native callback. Keep playing
        # it without the API before mounting the next player's fallback clock.
        old_idle = stage.locator(":scope > video").element_handle()
        baseline = old_idle.evaluate("v => v.getVideoPlaybackQuality().totalVideoFrames")
        page.wait_for_function(
            "([v, previous]) => v.getVideoPlaybackQuality().totalVideoFrames >= previous + 3",
            arg=[old_idle, baseline],
            timeout=10000,
        )
        old_idle.dispose()
        preview.get_by_role("button", name="인사하기", exact=True).click()
        motion = verify_native_video(page, stage, loop=False)
        motion.evaluate("""v => new Promise(resolve => {
          v.pause(); v.addEventListener('seeked', resolve, {once:true}); v.currentTime = 1.1;
        })""")
        motion.dispose()
        preview.get_by_role("button", name=SAMPLES["intro"], exact=True).click()
        page.wait_for_function(
            """() => {
          const stage = document.querySelector('#studio-preview .cast-video-stage');
          const v = stage.querySelector(':scope > video');
          return stage.querySelector('[data-gesture-return]') && v.paused && v.readyState >= 2;
        }""",
            timeout=3000,
        )
        verify_native_video(page, stage, spoken=True, loop=False).dispose()
        expect(stage.locator(".cast-held-frame > *")).to_have_count(0)
        button.click()
    finally:
        native.evaluate("restore => restore()")
        native.dispose()
    verify_native_video(page, stage).dispose()


def verify_film_sample(page, preview, character, sample, next_card=None):
    from playwright.sync_api import expect

    stage = preview.locator(".cast-video-stage")
    preview.get_by_role("button", name=SAMPLES[sample], exact=True).click()
    handle = verify_native_video(page, stage, spoken=True, loop=False)
    digest = verify_video_bytes(page, handle, character, sample)
    if next_card is not None:
        next_card.click()
    elif sample == "intro":
        # Exercise the actual ended event without waiting for every full-length monologue.
        handle.evaluate("v => { v.currentTime = Math.max(0, v.duration - 0.25); }")
        expect(preview.get_by_role("button", name="재생 중지", exact=True)).to_have_count(0)
    else:
        preview.get_by_role("button", name="재생 중지", exact=True).click()
    page.wait_for_function("v => !v.isConnected && v.paused && !v.hasAttribute('src')", arg=handle)
    handle.dispose()
    return digest


def verify_glb(response, character, client):
    assert response.ok, (response.status, response.url)
    assert Path(urlparse(response.url).path).name.startswith(character + "-"), response.url
    # Chromium may evict a 16–20 MiB GLB from the inspection cache before a frame
    # appears. Read the immutable URL from the recorded browser response.
    resource = client.get(response.url)
    try:
        assert resource.ok and resource.headers.get("etag") == response.headers.get("etag")
        body = resource.body()
    finally:
        resource.dispose()
    assert body[:12] == struct.pack("<4sII", b"glTF", 2, len(body)), response.url
    length, kind = struct.unpack_from("<I4s", body, 12)
    assert kind == b"JSON", response.url
    gltf = json.loads(body[20 : 20 + length])
    assert gltf["meshes"] and any(mesh.get("primitives") for mesh in gltf["meshes"]), response.url
    height = gltf["scenes"][gltf.get("scene", 0)].get("extras", {}).get("companionHeight", 0)
    assert 1.3 < height < 2.2, (character, height)
    joints = {gltf["nodes"][idx]["name"] for skin in gltf["skins"] for idx in skin["joints"]}
    assert {
        "Hips",
        "HeadBone",
        "Hand.L",
        "Hand.R",
        "Shin.L",
        "Shin.R",
        "Foot.L",
        "Foot.R",
        "Toe.L",
        "Toe.R",
    } <= joints
    shapes = {
        name for mesh in gltf["meshes"] for name in mesh.get("extras", {}).get("targetNames", [])
    }
    assert {"jawOpen", "mouthPucker", "mouthClose", "eyeBlink_L", "eyeBlink_R"} <= shapes
    assert {clip["name"] for clip in gltf["animations"]} == {
        "idle",
        "nod",
        "wave",
        "bow",
        "point",
        "tilt",
        "speak",
    }
    # Inspect the keyframe times actually shipped for each action.
    for clip in gltf["animations"]:
        for index in {sampler["input"] for sampler in clip["samplers"]}:
            accessor = gltf["accessors"][index]
            view = gltf["bufferViews"][accessor["bufferView"]]
            offset = 28 + length + view.get("byteOffset", 0) + accessor.get("byteOffset", 0)
            assert accessor["type"] == "SCALAR" and accessor["componentType"] == 5126
            times = struct.unpack_from(f"<{accessor['count']}f", body, offset)
            assert len(times) > 15 and all(abs(t - i / 60) < 0.00001 for i, t in enumerate(times))
    return hashlib.sha256(body).hexdigest()


def wait_for_frames(page, canvas, character):
    first_frame = int(canvas.get_attribute("data-rendered-frames"))
    page.wait_for_function(
        """({character, firstFrame}) => {
          const canvas = document.querySelector(`#studio-preview canvas[data-character="${character}"]`);
          return canvas?.dataset.still === "true" || Number(canvas?.dataset.renderedFrames) >= firstFrame + 3;
        }""",
        arg={"character": character, "firstFrame": first_frame},
    )


def wait_for_canvas(page, character):
    from playwright.sync_api import expect

    canvas = page.locator(f'#studio-preview canvas[data-character="{character}"]')
    expect(canvas).to_be_visible()
    expect(canvas).to_have_attribute("data-ready", "true", timeout=20000)
    expect(canvas).to_have_attribute("data-full-body", "true")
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
    surface = canvas.locator("..") if canvas.get_attribute("data-full-body") == "true" else canvas
    bounds = surface.bounding_box()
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
    full_body = canvas.get_attribute("data-full-body") == "true"
    if mobile and full_body:
        assert 44 < yaw <= 65, yaw
    else:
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
    title = "3D 캐릭터 옆모습" if angled else "캐릭터 전신"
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
    glb_requests, api_requests = [], []

    def record_request(request):
        path = urlparse(request.url).path
        if path.endswith(".glb"):
            glb_requests.append(path)
        if path.startswith("/api/"):
            api_requests.append(path)

    def record_glb(response):
        filename = Path(urlparse(response.url).path).name
        if filename.endswith(".glb"):
            character = filename.split("-", 1)[0]
            if character in CAST:
                glbs[character] = response

    page.on("request", record_request)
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
    landing = page.goto(base + "/", wait_until="load")
    assert landing.ok and landing.headers.get("content-security-policy"), landing.headers
    assert page.evaluate("Array.isArray(window.studioCspViolations)")
    cast = page.get_by_role("group", name=re.compile(r"^(3D|영상|3D · 영상) 캐릭터 선택$"))
    painted = page.get_by_role("group", name="2D 캐릭터 선택", exact=True)
    expect(cast.get_by_role("button")).to_have_count(len(CAST))
    expect(painted.get_by_role("button")).to_have_count(3)
    expect(cast).to_be_visible()
    expect(painted).to_be_visible()
    assert cast.bounding_box()["y"] < painted.bounding_box()["y"], "3D cards should appear first"
    photos = set()
    for character, name in CAST.items():
        card = cast.locator(f'button[data-character="{character}"]')
        expect(card).to_have_accessible_name(re.compile(name))
        photo = card.locator("img")
        expect(photo).to_be_visible()
        src, width, height = photo.evaluate(
            """async image => {
              await image.decode();
              return [image.currentSrc, image.naturalWidth, image.naturalHeight];
            }"""
        )
        assert width > 0 and height > 0, (character, width, height)
        original = FILM_ROOT / character / "portrait.webp"
        if original.is_file():
            assert photo.evaluate("""img => {
                const picture = img.getBoundingClientRect(), frame = img.parentElement.getBoundingClientRect();
                return getComputedStyle(img).objectFit === "contain" &&
                  Math.abs(picture.height - frame.height) < 1 && picture.left >= frame.left - 1 &&
                  picture.right <= frame.right + 1;
            }"""), f"{character}: cropped reference portrait"
            resource = context.request.get(src)
            try:
                assert resource.ok and resource.body() == original.read_bytes(), character
            finally:
                resource.dispose()
        photos.add(src)
    assert len(photos) == len(CAST), "The six cards must show distinct decoded portraits"
    assert not glb_requests, f"Model requested before card selection: {glb_requests}"
    preview = page.locator("#studio-preview")
    if has_film("seorin"):
        expect(cast.locator('button[data-character="seorin"]')).to_have_attribute(
            "aria-pressed", "true"
        )
        expect(cast.get_by_role("button", pressed=True)).to_have_count(1)
        verify_native_video(page, preview.locator('[data-character-video="서린"]')).dispose()
    stop = preview.get_by_role("button", name="재생 중지", exact=True)

    def stop_and_check(source):
        expect(stop).to_have_count(0)
        audio.send("Runtime.evaluate", {"expression": "0"})
        assert source[0] in disconnected or source[1] in closed, "Previous audio remains connected"

    def play_sample(canvas, character, sample, next_card=None):
        prior_sources = len(sources)
        # Interrupt on the same paint that proves native playback animated the model.
        # Software WebGL and the audio device can advance at very different rates.
        next_button = next_card.element_handle() if next_card is not None else None
        interruption = canvas.evaluate_handle(
            """(canvas, {nextButton, greeting}) => ({ result: new Promise(resolve => {
              const deadline = performance.now() + 30000;
              let bowed = false;
              let spoke = false;
              function test() {
                const stop = [...document.querySelectorAll('#studio-preview button')]
                  .find(button => button.textContent.trim() === '재생 중지');
                const {mouthOpen, gesture, torsoInclination} = canvas.dataset;
                if (stop && (!greeting || gesture === 'bow')) {
                  spoke ||= Number(mouthOpen) > 0.02;
                  bowed ||= Number(torsoInclination) > 12;
                }
                if (stop && spoke && (!greeting || bowed)) {
                  (nextButton ?? stop).click();
                  resolve(true);
                } else if (performance.now() < deadline) {
                  requestAnimationFrame(test);
                } else {
                  resolve(false);
                }
              }
              requestAnimationFrame(test);
            }) })""",
            {"nextButton": next_button, "greeting": sample == "greeting"},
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
        if next_button is not None:
            next_button.dispose()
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
        if index + 1 < len(characters):
            following = cast.locator(f'button[data-character="{characters[index + 1]}"]')
        else:
            following = painted.get_by_role("button", name=re.compile("이솔"))
        if has_film(character):
            stage = preview.locator(f'[data-character-video="{name}"]')
            idle_video = verify_native_video(page, stage)
            verify_video_bytes(page, idle_video, character, "idle")
            idle_video.dispose()
            if character == "hana":
                page.emulate_media(reduced_motion="reduce")
                expect(stage.locator("video")).to_have_count(0)
                expect(stage.get_by_role("img", name=name + " 전신")).to_be_visible()
                preview.get_by_role("button", name=SAMPLES["intro"], exact=True).click()
                reduced_clip = verify_native_video(page, stage, spoken=True, loop=False)
                assert reduced_clip.get_attribute("aria-hidden") == "true"
                reduced_clip.dispose()
                expect(stage.get_by_role("img", name=name + " 전신")).to_be_visible()
                preview.get_by_role("button", name="재생 중지", exact=True).click()
                page.emulate_media(reduced_motion="no-preference")
                verify_native_video(page, stage).dispose()
            expect(preview.locator("canvas")).to_have_count(0)
            if sheet:
                pictures[character] = stage.screenshot()
            selector = preview.get_by_role("combobox", name="미리보기 형식", exact=True)
            expect(selector).to_have_value("film")
            selector.select_option("model")
            canvas = wait_for_canvas(page, character)
            models.add(verify_glb(glbs[character], character, context.request))
            if side_sheet or character == "hana":
                before_orbit = capture_canvas(page, canvas)
                side_views[character] = turn_model(page, canvas, audio, character, bool(profile))
                assert side_views[character] != before_orbit, (
                    "The interactive orbit did not change the frame"
                )
            selector.select_option("film")
            verify_native_video(page, stage).dispose()
            if character == "seorin":
                check_gesture_interruption(page, preview, cast, character)
            prior_sources = len(sources)
            for clip, label in (
                ("bow", "인사하기"),
                ("wave", "손인사"),
                ("nod", "끄덕이기"),
                ("tilt", "갸웃하기"),
                ("point", "가리키기"),
            ):
                button = preview.get_by_role("button", name=label, exact=True)
                if not (FILM_ROOT / character / f"{clip}.mp4").exists():
                    expect(button).to_have_count(0)
                    continue
                button.click()
                motion_video = verify_native_video(page, stage, loop=False)
                verify_video_bytes(page, motion_video, character, clip)
                motion_video.dispose()
            for sample in ("intro", "dialogue", "greeting"):
                voice_clips.add(
                    verify_film_sample(
                        page,
                        preview,
                        character,
                        sample,
                        following if sample == "greeting" else None,
                    )
                )
            assert len(sources) == prior_sources, (
                "A second audio player started during video playback"
            )
            print(
                f"{'mobile' if profile else 'desktop'} {character}: video, three muxed clips, switch",
                flush=True,
            )
            previous_canvas = None
            continue
        canvas = wait_for_canvas(page, character)
        assert character in glbs, f"{character} did not request a registered GLB"
        models.add(verify_glb(glbs[character], character, context.request))
        expect(canvas).to_have_attribute("data-gesture", "idle")
        expect(canvas).to_have_attribute("data-mouth-open", neutral)
        expect(canvas).to_have_attribute("data-arm-lift", neutral)
        close_view = preview.get_by_role("button", name="얼굴 가까이 보기", exact=True)
        show_body = preview.get_by_role("button", name="전신 보기", exact=True)
        full_frame = capture_canvas(page, canvas)
        close_view.click()
        wait_for_frames(page, canvas, character)
        assert capture_canvas(page, canvas) != full_frame
        show_body.click()
        wait_for_frames(page, canvas, character)
        expect(close_view).to_be_visible()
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
        if character == "hana":
            for label, gesture, channel, threshold in (
                ("인사하기", "bow", "torsoInclination", 12),
                ("손인사", "greeting", "armLift", 0.1),
            ):
                preview.get_by_role("button", name=label, exact=True).click()
                page.wait_for_function(
                    """({node, gesture, channel, threshold}) =>
                      node.dataset.gesture === gesture && Number(node.dataset[channel]) > threshold""",
                    arg={
                        "node": canvas.element_handle(),
                        "gesture": gesture,
                        "channel": channel,
                        "threshold": threshold,
                    },
                )
        for sample in ("intro", "dialogue"):
            voice_clips.add(play_sample(canvas, character, sample))
            expect(canvas).to_have_attribute("data-gesture", "idle")
            expect(canvas).to_have_attribute("data-mouth-open", neutral)
        voice_clips.add(play_sample(canvas, character, "greeting", following))
        previous_canvas = canvas
        print(
            f"{'mobile' if profile else 'desktop'} {character}: full body, three Korean clips, model switch",
            flush=True,
        )

    # The last 3D greeting was interrupted by selecting the painted 이솔 card.
    expect(preview.locator("canvas")).to_have_count(0)
    expect(following).to_have_attribute("aria-pressed", "true")
    painted_model = preview.locator('svg[data-character="isol"]')
    expect(painted_model).to_be_visible()
    expect(painted_model.get_by_test_id("avatar-character")).to_have_attribute(
        "data-gesture", "idle"
    )
    meter = preview.get_by_role("meter", name="음성 레벨")
    expect(meter).to_have_attribute("value", neutral)
    before = len(sources)
    # Interrupt on the same animation frame that measures audible 2D speech.
    interruption = cast.get_by_role("button", name=re.compile("현우")).evaluate_handle(
        """button => ({ result: new Promise(resolve => {
          const deadline = performance.now() + 15000;
          function check() {
            const meter = document.querySelector('#studio-preview meter');
            if (meter?.value > 0.02) {
              button.click();
              resolve(true);
            } else if (performance.now() < deadline) {
              requestAnimationFrame(check);
            } else {
              resolve(false);
            }
          }
          requestAnimationFrame(check);
        }) })"""
    )
    preview.get_by_role("button", name=SAMPLES["intro"], exact=True).click()
    assert interruption.evaluate("watch => watch.result"), "Painted 이솔 did not animate the meter"
    interruption.dispose()
    assert len(sources) > before, "Painted 이솔 did not create a native audio source"
    stop_and_check(sources[-1])
    expect(painted_model).to_have_count(0)
    if has_film("hyeonu"):
        verify_native_video(page, preview.locator(".cast-video-stage"), spoken=False).dispose()
    else:
        returned = wait_for_canvas(page, "hyeonu")
        expect(returned).to_have_attribute("data-gesture", "idle")
        expect(returned).to_have_attribute("data-mouth-open", neutral)
    assert not api_requests, f"Free samples used the Gateway API: {api_requests}"
    assert len(models) == len(CAST), "Characters reuse the same GLB bytes"
    assert len(voice_clips) == len(CAST) * len(SAMPLES), (
        "Speech samples reuse the same encoded audio"
    )
    assert not errors, errors
    violations = page.evaluate("window.studioCspViolations")
    assert violations == [], violations
    if sheet:
        assert len(set(pictures.values())) == len(CAST), "Characters render the same pixels"
        save_sheet(context, pictures, sheet)
    if side_sheet and side_views:
        save_sheet(context, side_views, side_sheet, angled=True)
    print(
        f"Cast studio verified on {'mobile' if profile else 'desktop'}: "
        f"{len(photos)} landing portraits, {len(models)} GLBs, {len(voice_clips)} speech clips, "
        "and cast playback interruption in both directions"
    )
    context.close()


def check_live_reply(page, models):
    """Drive the paired player with a known Korean recording in place of an external TTS service."""
    from playwright.sync_api import expect

    models.select_option("seorin")
    recording = (ROOT / "apps/web/src/audio3d/seorin-dialogue.mp3").read_bytes()

    def reply(route):
        if route.request.method == "DELETE":
            route.fulfill(status=204)
        elif route.request.method == "POST":
            assert route.request.post_data_json["voice"] == "seorin"
            route.fulfill(json={"id": "voice-check", "status": "queued", "segments": []})
        else:
            route.fulfill(
                json={
                    "id": "voice-check",
                    "status": "completed",
                    "segments": [
                        {"text": "오늘 하루는 어땠어요?", "gesture": "nod", "audio_id": "sample"}
                    ],
                }
            )

    page.route(re.compile(r"/api/sessions/[^/]+/turns(?:/voice-check)?$"), reply)
    page.route(
        "**/audio/sample", lambda route: route.fulfill(content_type="audio/mpeg", body=recording)
    )
    page.get_by_label("메시지", exact=True).fill("목소리를 들려주세요.")
    with observe_playback(page) as playback:
        page.get_by_role("button", name="전송", exact=True).click()
        portrait = page.locator('[data-live-portrait="seorin"]')
        expect(portrait).to_be_visible()
        trace = portrait.evaluate_handle("""node => {
          const boxes = new Set(), positions = new Set();
          return {sample() {
            const video = node.querySelector('video[data-live-track]');
            const anchor = node.querySelector('.live-cast-anchor');
            const mouth = node.querySelector('.live-cast-mouth');
            if (mouth) boxes.add(mouth.getAttribute('viewBox'));
            if (anchor) positions.add(anchor.getAttribute('transform'));
            return boxes.size >= 3 && positions.size >= 2 && video && video.muted
              && !video.paused && video.currentTime > 0.08;
          }};
        }""")
        page.wait_for_function("trace => trace.sample()", arg=trace, timeout=12000)
        trace.dispose()
        duration = played_mp3_duration(playback, recording)
        models.select_option("isol")
        expect(portrait).to_have_count(0)
        page.wait_for_function("p => p.played?.elapsed !== undefined", arg=playback, timeout=5000)
        assert 0 < playback.evaluate("p => p.played.elapsed") < duration

    # Let a second real spoken turn finish, withhold the normal idle response and
    # inspect the exact handoff from the tracked mouth to the ordinary idle film.
    models.select_option("seorin")
    stage = page.locator('.workspace [data-character-video="서린"]')
    verify_native_video(page, stage).dispose()
    pending = []
    page.get_by_label("메시지", exact=True).fill("한 번 더 들려주세요.")
    with observe_playback(page) as playback:
        page.get_by_role("button", name="전송", exact=True).click()
        idle = portrait.locator('video[data-live-track="idle"]')
        expect(idle).to_be_visible(timeout=14000)
        talking = idle.element_handle()
        page.wait_for_function("v => !v.paused && v.currentTime > 0.09", arg=talking)
        page.route("**/idle-*.mp4", lambda route: pending.append(route))
        expect(portrait).to_have_count(0, timeout=12000)
        expect(stage.locator("canvas")).to_be_visible()
        assert not stage.locator(".live-cast-mouth").count()
        page.wait_for_function(
            "v => !v.isConnected && v.paused && !v.hasAttribute('src')", arg=talking
        )
        talking.dispose()
        page.wait_for_function("p => p.played?.elapsed !== undefined", arg=playback)
        assert playback.evaluate("p => p.played.elapsed") >= duration - 0.12
        assert pending
        for route in pending:
            route.continue_()
        page.unroute("**/idle-*.mp4")
        verify_native_video(page, stage).dispose()
        expect(stage.locator(".cast-held-frame > *")).to_have_count(0)


def check_dating_cast(browser, base, profile, token):
    from playwright.sync_api import expect

    context = browser.new_context(**profile)
    try:
        page = context.new_page()
        page.goto(base)
        page.get_by_label("연결 토큰", exact=True).fill(token)
        page.get_by_role("button", name="연결", exact=True).click()
        page.get_by_role("button", name="가상 소개팅", exact=True).click()
        models = page.get_by_label("캐릭터 표현", exact=True)
        expect(models).to_have_value("seorin")
        adults = ["seorin", "isol", "jihu", "hyeonu"]
        assert set(models.locator("option").evaluate_all("items => items.map(x => x.value)")) == {
            "",
            *adults,
        }
        for character in adults:
            models.select_option(character)
            if has_film(character):
                stage = page.locator(f'.workspace [data-character-video="{CAST[character]}"]')
                verify_native_video(page, stage, spoken=False).dispose()
            else:
                canvas = page.get_by_role("img", name=CAST[character] + " 3D 캐릭터", exact=True)
                expect(canvas).to_have_attribute("data-ready", "true", timeout=30000)
                expect(canvas).to_have_attribute("data-full-body", "true")
            question = CAST[character] + "님, 오늘 하루 어땠어요?"
            message = page.get_by_label("메시지", exact=True)
            message.fill(question)
            with page.expect_request(
                lambda r: r.method == "POST" and r.url.endswith("/turns")
            ) as turn:
                page.get_by_role("button", name="전송", exact=True).click()
            assert turn.value.post_data_json == {"text": question, "voice": character}
            expect(message).to_have_value("")
            expect(page.get_by_text("대화 준비됨", exact=True)).to_be_visible(timeout=15000)
        if has_film("seorin"):
            check_live_reply(page, models)
        models.select_option("")
        expect(page.locator(".workspace canvas, .workspace video")).to_have_count(0)
    finally:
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
            for profile in ({}, mobile):
                check_dating_cast(browser, base, profile, token)
            browser.close()


if __name__ == "__main__":
    main()
