"""Capture the studio's painted poses with a fixed 60 Hz clock, including every frame of each bow."""

import argparse
import json
import sys
from functools import partial
from http.server import ThreadingHTTPServer
from pathlib import Path
from threading import Thread

from playwright.sync_api import sync_playwright

parser = argparse.ArgumentParser(description=__doc__)
for argument in ("app", "baseline_dist", "candidate_dist", "output"):
    parser.add_argument(argument, type=Path)
parser.add_argument(
    "--chromium",
    help="System Chromium, or leave unset to use the Playwright installation",
)
parser.add_argument(
    "--bow-sequence",
    action="store_true",
    help="Save every native bow frame as well as the usual gesture evidence",
)
args = parser.parse_args()
REPO = args.app.resolve()
baseline = args.baseline_dist.resolve()
candidate = args.candidate_dist.resolve()
out = args.output.resolve()
sys.path.insert(0, str(REPO / "scripts"))
from portrait_proportions import (
    PLATES,
    stop_arm_trace,
    trace_arm_transitions,
    verify_isol_greeting_lift,
)

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "motion60"))
from bow2d import CLOCK, QuietHandler

JOINTS = "(" + (REPO / "scripts/portrait_joints.js").read_text() + ")"
joints = {
    "bow": tuple(sorted(set(range(0, 64, 4)) | {29, 55, 63, 99, 156})),
    "point": (0, 13, 30, 36, 42, 56, 72, 96, 103, 156),
    "greeting": (0, 9, 15, 23, 40, 54, 91, 156),
    "tilt": (0, 21, 50, 89),
    "nod": (0, 17, 30, 50),
}
MEASURE = """(svg, {frame, cue, marks}) => {
    // RAF controls the joints; the facial CSS transitions are compositor
    // animations. Evaluate their native keyframes on the same capture clock.
    if (frame === 0) svg.captureTransitions = new WeakMap();
    const time = frame * 1000 / 60;
    for (const transition of svg.getAnimations({subtree: true})) {
        if (!(transition instanceof CSSTransition)) continue;
        if (!svg.captureTransitions.has(transition)) svg.captureTransitions.set(transition, time);
        transition.pause();
        transition.currentTime = time - svg.captureTransitions.get(transition);
    }
    const inverse = svg.getScreenCTM().inverse();
    const channel = name => parseFloat(svg.style.getPropertyValue('--' + name)) || 0;
    const head = svg.querySelector('.avatar-panel__head');
    const chest = svg.querySelector('.narration__torso');
    const neck = head.parentElement;
    const shoulder = svg.querySelector('.narration__arm');
    const elbow = shoulder.querySelector('.narration__forearm');
    const hand = elbow.querySelector('.avatar-panel__hand');
    const stageMatrix = node => inverse.multiply(node.getScreenCTM());
    const pivot = node => getComputedStyle(node).transformOrigin.split(' ').map(parseFloat);
    const mark = (node, coordinates) => {
        const point = new DOMPoint(...coordinates).matrixTransform(stageMatrix(node));
        return [point.x, point.y].map(n => Number(n.toFixed(3)));
    };
    const hip = svg.style.getPropertyValue('--hip-pivot').split(' ').map(parseFloat);
    const skull = stageMatrix(head);
    const rightShoulder = pivot(shoulder);
    const leftShoulder = [2 * hip[0] - rightShoulder[0], rightShoulder[1]];
    const faceKey = axis => Number(svg.querySelector('[data-face-key=' + axis + ']')?.getAttribute('scale') || 0);
    return {
        frame, cue, head: channel('bow-head'), torso: channel('bow-hinge'),
        headAngle: channel('head-angle'), chestAngle: channel('torso-angle'),
        pitch: faceKey('pitch'), yaw: faceKey('yaw'),
        skullVolume: [Math.hypot(skull.a, skull.b), Math.hypot(skull.c, skull.d), skull.a*skull.c + skull.b*skull.d],
        eyes: mark(head, marks.eyes), chin: mark(head, marks.chin), crown: mark(head, [marks.chin[0], 5]),
        relaxed: mark(chest, rightShoulder), leftShoulder: mark(chest, leftShoulder),
        base: mark(chest, pivot(neck)), neck: mark(neck, pivot(neck)),
        hip: mark(svg.querySelector('.narration__pelvis'), hip),
        shoulder: mark(shoulder, rightShoulder), elbow: mark(elbow, pivot(elbow)), wrist: mark(hand, pivot(hand)),
        wristAngle: channel('wrist-angle'), forearmScale: channel('forearm-scale-y'),
        lift: channel('arm-lift'), bend: channel('elbow-angle'), index: channel('finger-curl'),
        upper: channel('upper-arm-angle'), neckOrigin: pivot(neck),
        rib: mark(chest, [hip[0], (hip[1] + pivot(neck)[1]) * 0.5])
    };
}"""

out.mkdir(exist_ok=True, parents=True)
with sync_playwright() as pw:
    browser = pw.chromium.launch(executable_path=args.chromium)
    for version, folder in [("old", baseline), ("new", candidate)]:
        if not (folder / "index.html").is_file():
            raise FileNotFoundError(folder / "index.html")
        with ThreadingHTTPServer(
            ("127.0.0.1", 0), partial(QuietHandler, directory=str(folder))
        ) as server:
            Thread(target=server.serve_forever, daemon=True).start()
            url = f"http://127.0.0.1:{server.server_port}"
            for actor, (_, (ox, oy, sz), lmks) in PLATES.items():
                path = out / version / actor
                path.mkdir(exist_ok=True, parents=True)
                marks = {
                    name: [ox + x * sz, oy + y * sz] for name, (x, y) in lmks.items()
                }
                page = browser.new_page(
                    viewport={"width": 1190, "height": 840}, device_scale_factor=2
                )
                try:
                    page.add_init_script(f"({CLOCK})()")
                    page.goto(url, wait_until="domcontentloaded")
                    page.get_by_role("group", name="2D 캐릭터 선택").locator(
                        f"button[data-character={actor}]"
                    ).evaluate("b=>b.click()")
                    svg = page.locator(f"#studio-preview svg[data-character={actor}]")
                    svg.locator("[data-testid=avatar-character]").wait_for(
                        state="attached"
                    )
                    svg.evaluate(
                        "e=>e.scrollIntoView({block:'center',behavior:'instant'})"
                    )
                    page.evaluate("document.fonts.ready")
                    page.evaluate("Array.from({length:30},bowClock)")
                    results = {}
                    for cue, shots in joints.items():
                        if version == "old" and cue != "bow":
                            continue
                        trigger = page.locator(
                            "#studio-preview [data-motion=" + cue + "]"
                        )
                        if cue in ("greeting", "point"):
                            trigger.evaluate("b=>b.click()")
                            for _ in range(150):
                                page.evaluate("window.bowClock()")
                                if svg.locator(
                                    f".avatar-panel__hand [data-pose={cue}] image"
                                ).count():
                                    break
                            else:
                                raise ValueError((actor, cue, "could not load gesture"))
                            page.evaluate("Array.from({length:240},bowClock)")
                        trace = (
                            trace_arm_transitions(svg)
                            if version == "new"
                            and actor == "isol"
                            and cue == "greeting"
                            else None
                        )
                        trigger.evaluate("b=>b.click()")
                        frames = []
                        samples = {}
                        for f in range(max(max(shots) + 1, 157 if cue == "bow" else 1)):
                            if f:
                                page.evaluate("window.bowClock()")
                            frames.append(
                                svg.evaluate(
                                    MEASURE, {"frame": f, "cue": cue, "marks": marks}
                                )
                            )
                            if f in shots or (args.bow_sequence and cue == "bow"):
                                dest = path / f"{cue}-{f:03}.png"
                                page.screenshot(path=dest, clip=svg.bounding_box())
                                if version == "new" and cue == "bow" and f == 63:
                                    svg.evaluate(
                                        "s=>s.removeAttribute('data-face-turn')"
                                    )
                                    page.screenshot(
                                        path=path / "nofilter.png",
                                        clip=svg.bounding_box(),
                                    )
                                    svg.evaluate(
                                        "s=>s.setAttribute('data-face-turn','')"
                                    )
                                if (
                                    version == "new"
                                    and cue in ("point", "greeting")
                                    and frames[-1]["lift"] > 0.04
                                ):
                                    samples[f] = svg.evaluate(JOINTS)
                                    samples[f]["rightmostHand"] = svg.evaluate(
                                        JOINTS, True
                                    )
                        if trace:
                            captured, problems = stop_arm_trace(trace)
                            assert not problems, problems
                            samples["ascent"] = verify_isol_greeting_lift(captured)
                        results[cue] = [frames, samples]
                        page.evaluate("Array.from({length:230},bowClock)")
                    (path / "measurements.json").write_text(json.dumps(results))
                    print(version, actor, "complete", flush=True)
                finally:
                    page.close()
            server.shutdown()
    browser.close()
