"""Measure production avatar rendering and compositor presentations without an FPS gate.

Run after building apps/web. Pass --headed for a real desktop window or --swiftshader
to deliberately measure software WebGL. The mobile device profile emulates a Pixel 7
viewport, DPR and touch in desktop Chromium. A phone GPU is required for phone results.
Use --pixel-audit with Pillow for a separate, instrumented run that hashes presented avatar crops.
"""

import argparse
import base64
import bisect
import hashlib
import importlib.util
import io
import json
import math
import os
import secrets
import statistics
import sys
import tempfile
from pathlib import Path

from cast_voice_smoke import loopback_server
from playwright.sync_api import expect, sync_playwright

ROOT = Path(__file__).resolve().parents[1]
CAST = ["hana", "isol", "seorin", "doyun", "jihu", "hyeonu"]
PAINTED = {"hana", "isol", "seorin"}
ACTIONS = {
    "bow": "bow",
    "wave": "greeting",
    "point": "point",
    "tilt": "tilt",
    "nod": "nod",
    "speech": "nod",
}

# post-render canvas counter for 3D; atomic batches of painted SVG pose channels for 2D.
# Start the steady-state window when the selected cue has actually started. Audio must
# also have nonzero energy; the receipt of an audio request alone is insufficient.
MEASURE = """(button, {format, gesture, speech, duration, mark}) => new Promise(resolve => {
  const stage = document.querySelector('#studio-preview');
  const surface = stage.querySelector(format === '3D' ? 'canvas' : 'svg[data-character]');
  const meter = stage.querySelector('meter');
  const started = performance.now(), frames = [];
  let windowStart, maxLevel = 0, maxMouth = 0, maxLift = 0, previous = -1, timeout;
  const observer = new MutationObserver(() => {
    const now = performance.now();
    const is3D = format === '3D';
    const frame = is3D ? Number(surface.dataset.renderedFrames) : 0;
    if (is3D && frame === previous) return;
    previous = frame;
    const cue = is3D ? surface.dataset.gesture : surface.querySelector('[data-gesture]')?.dataset.gesture;
    const level = meter?.value || 0;
    if (windowStart === undefined && cue === gesture && (!speech || level > .02)) {
      windowStart = performance.now();
      performance.mark(mark + '-start');
      timeout = setTimeout(() => finish(true), duration);
    }
    if (windowStart !== undefined) {
      frames.push(now);
      maxLevel = Math.max(maxLevel, level);
      if (is3D) maxMouth = Math.max(maxMouth, Number(surface.dataset.mouthOpen));
      maxLift = Math.max(maxLift, Number(is3D ? surface.dataset.armLift : surface.style.getPropertyValue('--arm-lift')));
    }
  });
  observer.observe(surface, {attributes:true, attributeFilter:[format === '3D' ? 'data-rendered-frames' : 'style']});
  function finish(active) {
    observer.disconnect();
    clearTimeout(timeout); clearTimeout(watchdog);
    const end = performance.now();
    performance.mark(mark + '-end');
    resolve({active, epoch_ms:windowStart === undefined ? null : performance.timeOrigin + windowStart,
             duration_ms:windowStart === undefined ? end - started : end - windowStart,
             cue_start_ms:windowStart === undefined ? null : windowStart-started, max_level:maxLevel,
             max_mouth:format === '3D' ? maxMouth : null, max_arm_lift:maxLift,
             timestamps_ms:frames.map(t => Math.max(0, t - windowStart))});
  }
  const watchdog = setTimeout(() => finish(false), duration + 12000);
  button.click();
})"""


def metrics(times, elapsed):
    intervals = [b - a for a, b in zip(times, times[1:])]
    sorted_intervals = sorted(intervals)
    # Counts change only at an event or when an event leaves the half-open
    # [start, start + 1000) window. Include the trailing complete window.
    minimum = None
    if elapsed >= 1000:
        last_start = elapsed - 1000
        counts = [
            bisect.bisect_left(times, 1000) - bisect.bisect_left(times, 0),
            bisect.bisect_left(times, elapsed) - bisect.bisect_left(times, last_start),
        ]
        counts.extend(
            bisect.bisect_right(times, t + 1000) - bisect.bisect_right(times, t)
            for t in times
            if t < last_start
        )
        minimum = min(counts)
    return {
        "frames": len(times),
        "min_frames_in_full_1s": minimum,
        "fps": round(len(times) * 1000 / elapsed, 2) if elapsed else None,
        "median_ms": round(statistics.median(intervals), 2) if intervals else None,
        "p95_ms": round(sorted_intervals[math.ceil(0.95 * len(intervals)) - 1], 2)
        if intervals
        else None,
        "longest_ms": round(max(intervals), 2) if intervals else None,
    }


def audit_pixels(captures, area, window, duration):
    from PIL import Image

    changed, unique, previous = [], set(), None
    x, y, width, height, viewport_width, viewport_height = area
    for event in captures:
        elapsed = event["metadata"]["timestamp"] * 1000 - window
        if not 0 <= elapsed < duration:
            continue
        with Image.open(io.BytesIO(base64.b64decode(event["data"]))) as image:
            scale_x = image.width / viewport_width
            scale_y = image.height / viewport_height
            # Exclude the meter, captions, controls and other changing page content.
            rect = (x * scale_x, y * scale_y, (x + width) * scale_x, (y + height) * scale_y)
            crop = image.crop(tuple(round(value) for value in rect))
            digest = hashlib.sha256(crop.tobytes()).digest()
        unique.add(digest)
        if digest != previous:
            changed.append(elapsed)
            previous = digest
    return {"distinct_pixel_hashes": len(unique), "changes": metrics(changed, duration)}


def measure_actor(page, cdp, character, kind, duration, pixel_audit, output):
    gallery = (
        page.locator(".cast-grid-3d")
        if kind == "3D"
        else page.get_by_role("group", name="2D 캐릭터 선택", exact=True)
    )
    option = gallery.locator(f'button[data-character="{character}"]')
    # Timestamp the actual input; keep card scrolling outside the model-load measurement.
    option.evaluate(
        "button => button.addEventListener('click', () => performance.mark('select-avatar'), {once:true})"
    )
    option.click()
    preview = page.locator("#studio-preview")
    surface = preview.locator("canvas" if kind == "3D" else f'svg[data-character="{character}"]')
    if kind == "3D":
        if (ROOT / f"apps/web/src/cast-video/{character}/manifest.json").is_file():
            preview.get_by_role("combobox", name="미리보기 형식", exact=True).select_option("model")
        expect(surface).to_have_attribute("data-ready", "true", timeout=45000)
    else:
        expect(surface.get_by_test_id("avatar-character")).to_be_visible(timeout=15000)
    ready = page.evaluate(
        "() => performance.now() - performance.getEntriesByName('select-avatar').at(-1).startTime"
    )
    surface.evaluate("node => node.scrollIntoView({block:'center',behavior:'instant'})")
    page.wait_for_timeout(900)
    if kind == "3D":
        expect(surface).not_to_have_attribute("data-rendered-frames", "0")
    output.update(
        {
            "ready_observed_ms": round(ready, 2),
            "surface": surface.evaluate("""s => ({css_size:[s.clientWidth,s.clientHeight],
        buffer:s.tagName === 'CANVAS'?[s.width,s.height]:null, meshes:s.dataset.meshCount || null})"""),
            "glbs": page.evaluate("""() => performance.getEntriesByType('resource')
                .map(r => new URL(r.name).pathname).filter(path => path.endsWith('.glb'))"""),
            "actions": {},
        }
    )

    stamps, marks, complete = [], {}, []

    def collect(batch):
        for event in batch["value"]:
            if event["name"] == "Display::FrameDisplayed" and event["ph"] == "I":
                stamps.append(event["ts"] / 1000)
            elif event["cat"] == "blink.user_timing" and event["name"].startswith("motion-pacing-"):
                marks[event["name"]] = event["ts"] / 1000

    def finish_trace(event):
        complete.append(event)

    cdp.on("Tracing.dataCollected", collect)
    cdp.on("Tracing.tracingComplete", finish_trace)
    cdp.send(
        "Tracing.start",
        {
            "categories": "blink.user_timing,disabled-by-default-display.framedisplayed",
            "transferMode": "ReportEvents",
        },
    )
    captures = []
    if pixel_audit:
        frame_session = page.context.new_cdp_session(page)
        area = surface.evaluate("""s => { const box = s.getBoundingClientRect();
          return [box.x, box.y, box.width, box.height, innerWidth, innerHeight]; }""")

        def captured(event):
            # Acknowledge immediately. Decode the crops only after the measurement ends.
            frame_session.send("Page.screencastFrameAck", {"sessionId": event["sessionId"]})
            captures.append(event)

        frame_session.on("Page.screencastFrame", captured)
        frame_session.send(
            "Page.startScreencast",
            {"format": "png", "maxWidth": 400, "maxHeight": 600, "everyNthFrame": 1},
        )
    records = {}
    for action, gesture in ACTIONS.items():
        control = (
            preview.get_by_role("button", name="자기소개 듣기", exact=True)
            if action == "speech"
            else preview.locator(f'button[data-motion="{gesture}"]')
        )
        if not control.count():
            output["actions"][action] = {"available": False}
            continue
        mark = "motion-pacing-" + action
        records[action] = control.evaluate(
            MEASURE,
            {
                "gesture": gesture,
                "format": kind,
                "speech": action == "speech",
                "duration": duration,
                "mark": mark,
            },
        )
    if pixel_audit:
        frame_session.send("Page.stopScreencast")
        frame_session.detach()
    cdp.send("Tracing.end")
    while not complete:
        page.wait_for_timeout(20)
    cdp.remove_listener("Tracing.dataCollected", collect)
    cdp.remove_listener("Tracing.tracingComplete", finish_trace)
    for action, result in records.items():
        start = marks.get("motion-pacing-" + action + "-start")
        end = marks["motion-pacing-" + action + "-end"]
        presented = sorted(t - start for t in stamps if start is not None and start <= t < end)
        frames = result.pop("timestamps_ms")
        epoch = result.get("epoch_ms")
        output["actions"][action] = {
            "available": True,
            **result,
            "pose": metrics(frames, result["duration_ms"]),
            "presented": metrics(presented, end - start) if start is not None else None,
            "pose_timestamps_ms": [round(t, 2) for t in frames],
            "presentation_timestamps_ms": [round(t, 2) for t in presented],
        }
        if pixel_audit and epoch is not None:
            output["actions"][action]["pixel_audit"] = audit_pixels(
                captures, area, epoch, result["duration_ms"]
            )


def main():
    p = argparse.ArgumentParser(description=__doc__)
    p.add_argument("--dist", type=Path, default=ROOT / "apps/web/dist")
    p.add_argument("--output", type=Path, required=True)
    p.add_argument(
        "--profiles", nargs="+", choices=["desktop", "mobile"], default=["desktop", "mobile"]
    )
    p.add_argument("--characters", nargs="+", choices=CAST, default=CAST)
    p.add_argument("--formats", nargs="+", choices=["2D", "3D"], default=["2D", "3D"])
    p.add_argument("--seconds", type=float, default=2.8)
    p.add_argument("--headed", action="store_true")
    p.add_argument(
        "--pixel-audit",
        action="store_true",
        help="record and hash compositor frames; adds capture overhead and requires Pillow",
    )
    p.add_argument("--swiftshader", action="store_true")
    args = p.parse_args()
    if args.pixel_audit and importlib.util.find_spec("PIL") is None:
        p.error("--pixel-audit needs Pillow")
    if args.seconds <= 0 or not (args.dist / "index.html").is_file():
        p.error("Build apps/web first and specify a positive duration")
    args.output.parent.mkdir(parents=True, exist_ok=True)
    sys.path.insert(0, str(ROOT / "services"))
    from gateway.api import create_app
    from gateway.config import Settings

    with tempfile.TemporaryDirectory() as tmp, sync_playwright() as pw:

        def gateway(port):
            return create_app(
                Settings(
                    port=port,
                    token=secrets.token_urlsafe(24),
                    data_dir=Path(tmp),
                    web_dir=args.dist.resolve(),
                )
            )

        with loopback_server(gateway) as base:
            launch_args = (
                ["--enable-unsafe-swiftshader", "--use-angle=swiftshader-webgl"]
                if args.swiftshader
                else []
            )
            browser = pw.chromium.launch(
                executable_path=os.getenv("SMOKE_BROWSER_EXECUTABLE"),
                args=launch_args,
                headless=not args.headed,
            )
            cdp = browser.new_browser_cdp_session()
            gpu = cdp.send("SystemInfo.getInfo")["gpu"]
            data = {
                "chromium": browser.version,
                "headed": args.headed,
                "pixel_audit": args.pixel_audit,
                "web_index_sha256": hashlib.sha256(
                    (args.dist / "index.html").read_bytes()
                ).hexdigest(),
                "gpu_devices": gpu["devices"],
                "gl_renderer": gpu.get("auxAttributes", {}).get("glRenderer"),
                "profiles": {},
            }
            for profile in args.profiles:
                settings = (
                    pw.devices["Pixel 7"]
                    if profile == "mobile"
                    else {"viewport": {"width": 1280, "height": 800}, "device_scale_factor": 1}
                )
                context = browser.new_context(**settings)
                page = context.new_page()
                baseline = page.evaluate(
                    """() => new Promise(resolve => { const ticks=[]; function tick(time){ticks.push(time); if(ticks.length<45)requestAnimationFrame(tick);else resolve(ticks);}requestAnimationFrame(tick); })"""
                )
                info = data["profiles"][profile] = {
                    "viewport": settings["viewport"],
                    "dpr": settings["device_scale_factor"],
                    "empty_raf_median_ms": round(
                        statistics.median(b - a for a, b in zip(baseline, baseline[1:])), 2
                    ),
                    "actors": {},
                }
                for character in args.characters:
                    for kind in args.formats:
                        if kind == "2D" and character not in PAINTED:
                            continue
                        page.goto(base, wait_until="load")
                        actor = info["actors"][kind + "-" + character] = {}
                        measure_actor(
                            page,
                            cdp,
                            character,
                            kind,
                            round(args.seconds * 1000),
                            args.pixel_audit,
                            actor,
                        )
                        print(
                            profile,
                            kind,
                            character,
                            {
                                k: (
                                    v.get("pose", {}).get("fps"),
                                    (v.get("presented") or {}).get("fps"),
                                )
                                for k, v in actor["actions"].items()
                            },
                            flush=True,
                        )
                        args.output.write_text(
                            json.dumps(data, ensure_ascii=False, indent=2) + "\n"
                        )
                context.close()
            browser.close()


if __name__ == "__main__":
    main()
