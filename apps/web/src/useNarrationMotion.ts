import { useLayoutEffect, useRef, useState, type RefObject } from "react";
import { isolGreetingPose } from "./isol-greeting-pose";
import { recordedBowFor } from "./recorded-bow";
import { paintIsolGreetingSleeve } from "./IsolGreetingSleeve";
import type { AvatarCharacter } from "./avatar-cast";
import {
  createNarrationMotion,
  type NarrationInput,
  type NarrationPose,
} from "./narration-motion";

const heldTilt = { hana: -5, seorin: -3.5, isol: 4 };
const armDepth = {
  hana: { planeCosine: 0.47, hand: 0.12, shoulder: 10, opened: 11 },
  seorin: { planeCosine: 0.78, hand: 0.11, shoulder: 4, opened: 19 },
  isol: { planeCosine: 0.44, hand: 0.14, shoulder: 13, opened: 12 },
};
type Arm = Exclude<NarrationPose["armPose"], "idle">;
type ArmRig = Readonly<{
  upperAngle: number;
  forearmX: number;
  forearmY: number;
}>;
const radians = Math.PI / 180;

function projectedScale(angle: number) {
  return Math.cos(angle * radians);
}

function ease(value: number) {
  const t = Math.max(0, Math.min(1, value));
  return t * t * (3 - 2 * t);
}

function readArmRig(svg: SVGSVGElement): ArmRig | undefined {
  const coordinates = (value: string) => value.split(" ").map(parseFloat);
  const [sx, sy] = coordinates(svg.style.getPropertyValue("--shoulder-pivot"));
  const [ex, ey] = coordinates(svg.style.getPropertyValue("--elbow-pivot"));
  const wrist = svg.querySelector<SVGGElement>(".avatar-panel__hand");
  const [wx, wy] = coordinates(wrist?.style.transformOrigin ?? "");
  if (![sx, sy, ex, ey, wx, wy].every(Number.isFinite)) return undefined;
  return {
    upperAngle: Math.atan2(ey - sy, ex - sx) / radians,
    forearmX: wx - ex,
    forearmY: wy - ey,
  };
}

function signedBend(upper: number, forearm: number) {
  return ((forearm - upper + 540) % 360) - 180;
}

function draw(
  svg: SVGSVGElement,
  previous: Map<string, string>,
  character: AvatarCharacter,
  pose: NarrationPose,
  rig: ArmRig | undefined,
  pitchKey: SVGFEDisplacementMapElement | null,
  yawKey: SVGFEDisplacementMapElement | null,
  lumbarLength: number,
) {
  function channel(name: string, value: number, unit = "") {
    const next = Math.round(value * 10000) / 10000 + unit;
    if (previous.get(name) !== next) {
      svg.style.setProperty(name, next);
      previous.set(name, next);
    }
  }
  const standingBow = pose.bowWeight > 0.001 || pose.bowHinge > 0.04;
  if (svg.hasAttribute("data-standing-bow") !== standingBow)
    svg.toggleAttribute("data-standing-bow", standingBow);
  const hinge = pose.bowHinge * radians;
  // The spine bends in the direction of each painted three-quarter view.
  // Project first the hip-to-ribs bone, then the ribs-to-clavicle bone.
  const side = { hana: -0.23, isol: 0.2, seorin: -0.21 }[character];
  const lumbar = 0.77 * hinge;
  const chest = 1.04 * hinge + 0.12 * pose.torsoPitch * radians;
  const lumbarScale = Math.cos(lumbar);
  const chestScale = Math.cos(chest);
  const shear = -side * Math.sin(chest);
  channel("--lumbar-scale", lumbarScale);
  channel("--lumbar-shear", -side * Math.sin(lumbar));
  channel("--rib-x", side * Math.sin(lumbar) * lumbarLength, "px");
  channel("--rib-y", (1 - lumbarScale) * lumbarLength, "px");
  channel("--chest-shear", shear);
  channel("--torso-scale-y", chestScale);
  // Invert just the rib projection at the clavicle. The centre of the skull
  // and the hanging arm travel with their joints but keep their own volume.
  channel("--counter-shear", -shear / chestScale);
  channel("--counter-height", 1 / chestScale);
  const pitch = standingBow ? pose.bowHead : pose.headPitch;
  const headTurn = Math.sin(pitch * radians);
  const yaw = Math.sin(pose.headYaw * radians);
  const deform = Math.abs(pitch) > 0.15 || Math.abs(pose.headYaw) > 0.2;
  if (svg.hasAttribute("data-face-turn") !== deform)
    svg.toggleAttribute("data-face-turn", deform);
  for (const [element, value] of [
    [pitchKey, (48 * headTurn) / Math.sin(40 * radians)],
    [yawKey, (56 * yaw) / Math.sin(24 * radians)],
  ] as const) {
    const next = String(Math.round(value * 1000) / 1000);
    if (element && element.getAttribute("scale") !== next)
      element.setAttribute("scale", next);
  }
  channel("--body-bank", side * (0.21 * pose.bowHinge + pose.bowWeight), "deg");
  channel("--hip-drop", pose.bowWeight * 1.25, "px");
  channel("--hip-shift", -side * pose.bowWeight * 5.4, "px");
  channel("--bow-hinge", pose.bowHinge, "deg");
  channel("--bow-head", pose.bowHead, "deg");
  channel("--hang-angle", -side * pose.bowHinge * 0.17, "deg");
  channel("--accent", pose.accent);
  channel(
    "--blink",
    Math.max(pose.blink, 0.34 * pose.bowGaze + 0.18 * pose.bowWeight),
  );
  channel("--gaze-x", pose.gazeX);
  channel("--gaze-y", pose.gazeY * (1 + 0.48 * pose.bowGaze));
  channel("--brow-lift", pose.browLift);
  channel("--head-angle", pose.headAngle + side * pitch * 0.32, "deg");
  channel("--neck-angle", pose.neckAngle + side * pitch * 0.13, "deg");
  channel("--torso-x", pose.torsoX * 0.22, "px");
  channel("--torso-y", -pose.breath * 0.24, "px");
  channel(
    "--torso-angle",
    pose.torsoAngle + side * pose.torsoPitch * 0.27 + pose.breath * 0.22,
    "deg",
  );
  channel("--fringe-angle", pose.fringeAngle, "deg");
  channel("--hair-angle", pose.hairAngle, "deg");
  channel("--lock-left-angle", pose.lockLeftAngle, "deg");
  channel("--lock-right-angle", pose.lockRightAngle, "deg");
  channel("--accessory-angle", pose.accessoryAngle, "deg");
  channel("--arm-lift", pose.armLift);
  channel("--elbow-open", pose.elbowOpen);
  // Only dissolve between two registrations at the very bottom of the reach.
  // The arm stays opaque through the visible arc, including its return.
  channel("--arm-opacity", ease(pose.armLift / 0.065));
  const profile = armDepth[character];
  const open = pose.elbowOpen;
  const close =
    character === "isol" && pose.armPose === "greeting" && rig?.forearmY
      ? isolGreetingPose(open)
      : undefined;
  if (close) paintIsolGreetingSleeve(svg, close.upperPaint, close.forearmPaint);
  const transit = ease(open / 0.27) * (1 - ease((open - 0.87) / 0.115));
  const hanging = Math.max(0, 89 - (rig?.upperAngle ?? 75));
  const shoulder =
    close?.shoulder ??
    (pose.armPose === "idle"
      ? 0
      : hanging * (1 - pose.armLift) +
        profile.shoulder * transit +
        pose.upperArmAngle);
  let elbow = 0;
  let forearmScale = 1;
  if (close) {
    elbow = close.elbow;
    forearmScale = close.forearmScale;
  } else if (rig && pose.armPose !== "idle") {
    // Bend a fixed-length forearm in a plane that turns toward the viewer.
    // The horizontal reach shortens most as the hand passes in front of the
    // body; the vertical reach keeps its length on the way up and back down.
    const native = Math.atan2(rig.forearmY, rig.forearmX) / radians;
    const basis = signedBend(rig.upperAngle, native);
    const flexion =
      (-basis - 6) * (1 - open) + profile.opened * open + pose.elbowAngle;
    const direction =
      (native + Math.min(flexion, -basis - 4) + shoulder) * radians;
    const plane = 1 - (1 - profile.planeCosine) * transit;
    const length = Math.hypot(rig.forearmX, rig.forearmY);
    const dx = length * Math.cos(direction) * plane;
    const dy = length * Math.sin(direction);
    forearmScale = Math.sqrt(
      Math.max(
        0.01,
        (dx * dx + dy * dy - rig.forearmX ** 2) / rig.forearmY ** 2,
      ),
    );
    const onPaint =
      Math.atan2(rig.forearmY * forearmScale, rig.forearmX) / radians;
    elbow = signedBend(onPaint + shoulder, Math.atan2(dy, dx) / radians);
  }
  const wristGuide = close
    ? 10 * Math.sin(Math.PI * open)
    : Math.min(28, Math.max(0, elbow - profile.opened) * 0.28) * transit;
  channel("--upper-arm-angle", shoulder, "deg");
  channel("--upper-arm-scale-y", close?.upperScale ?? 1);
  channel("--forearm-counter-scale-y", 1 / (close?.upperScale ?? 1));
  channel("--elbow-angle", elbow, "deg");
  channel("--forearm-scale-y", forearmScale);
  channel("--hand-counter-scale-y", 1 / forearmScale);
  channel("--wrist-angle", pose.wristAngle - wristGuide, "deg");
  channel("--palm-scale-x", projectedScale(pose.palmYaw));
  channel(
    "--palm-scale-y",
    close ? 1 - 0.43 * (1 - forearmScale) : 1 - profile.hand * transit,
  );
  channel("--palm-skew-y", pose.palmYaw * 0.09, "deg");
  channel("--finger-curl", pose.fingerCurl);
  channel("--finger-splay", pose.fingerSplay, "deg");
}

/** The painted hand changes twice per gesture; inter-frame motion stays on the SVG. */
export function useNarrationMotion(
  stage: RefObject<SVGSVGElement | null>,
  character: AvatarCharacter,
  ready: boolean,
  input: NarrationInput,
) {
  const latest = useRef(input);
  const refresh = useRef<(() => void) | undefined>(undefined);
  const [arm, setArm] = useState<Arm>();
  useLayoutEffect(() => {
    if (arm === "greeting" && character === "isol") refresh.current?.();
  }, [arm, character]);
  useLayoutEffect(() => {
    latest.current = input;
    refresh.current?.();
  }, [input]);

  useLayoutEffect(() => {
    const svg = stage.current;
    if (!svg || !ready) return;
    const recordedBow = recordedBowFor(character);
    let model = createNarrationMotion(character, 1, recordedBow);
    const neutral = model.advance(0, {
      level: 0,
      emotion: "neutral",
      gesture: "idle",
    });
    const preference = window.matchMedia?.("(prefers-reduced-motion: reduce)");
    let reduced = preference?.matches ?? false;
    let frame: number | undefined;
    let previousTime: number | undefined;
    let paintedArm: NarrationPose["armPose"] | undefined;
    let focus: { x: number; y: number } | undefined;
    const previous = new Map<string, string>();
    const rig = readArmRig(svg);
    const pitchKey = svg.querySelector<SVGFEDisplacementMapElement>(
      '[data-face-key="pitch"]',
    );
    const yawKey = svg.querySelector<SVGFEDisplacementMapElement>(
      '[data-face-key="yaw"]',
    );
    const pivotY = (key: string) =>
      parseFloat(svg.style.getPropertyValue(key).split(" ")[1]);
    const lumbarLength = pivotY("--hip-pivot") - pivotY("--rib-pivot");

    function paint(dt: number) {
      if (!svg) return;
      const current = latest.current;
      let pose: NarrationPose;
      if (preference?.matches || !window.requestAnimationFrame) {
        const held =
          current.armReady &&
          (current.gesture === "greeting" || current.gesture === "point")
            ? current.gesture
            : "idle";
        pose = {
          ...neutral,
          headAngle: current.gesture === "tilt" ? heldTilt[character] : 0,
          headY: current.gesture === "nod" ? 1.5 : 0,
          headPitch:
            current.gesture === "bow" ? 10 : current.gesture === "nod" ? 5 : 0,
          torsoPitch: current.gesture === "bow" ? 4 : 0,
          bowHinge: current.gesture === "bow" ? 7 : 0,
          bowHead: current.gesture === "bow" ? 10 : 0,
          bowWeight: current.gesture === "bow" ? 0.15 : 0,
          bowGaze: current.gesture === "bow" ? 0.23 : 0,
          armPose: held,
          armLift: held === "idle" ? 0 : 1,
          elbowOpen: held === "idle" ? 0 : 1,
        };
      } else {
        pose = model.advance(dt, { ...current, focus });
      }
      draw(svg, previous, character, pose, rig, pitchKey, yawKey, lumbarLength);
      if (paintedArm !== pose.armPose) {
        paintedArm = pose.armPose;
        setArm(paintedArm === "idle" ? undefined : paintedArm);
      }
    }
    function tick(now: number) {
      frame = undefined;
      if (document.hidden) return;
      paint(previousTime === undefined ? 0 : (now - previousTime) / 1000);
      previousTime = now;
      frame = window.requestAnimationFrame(tick);
    }
    function sync() {
      if (frame !== undefined) window.cancelAnimationFrame(frame);
      frame = undefined;
      previousTime = undefined;
      if (document.hidden) {
        focus = undefined;
        return;
      }
      if (reduced !== (preference?.matches ?? false)) {
        reduced = !reduced;
        focus = undefined;
        model = createNarrationMotion(character, 1, recordedBow);
      }
      paint(0);
      if (!preference?.matches && window.requestAnimationFrame)
        frame = window.requestAnimationFrame(tick);
    }
    function pointer(event: PointerEvent) {
      if (preference?.matches || event.pointerType === "touch" || !svg) return;
      const bounds = svg.getBoundingClientRect();
      if (!bounds.width || !bounds.height) return;
      const coordinate = (position: number, start: number, size: number) =>
        Math.max(-1, Math.min(1, (2 * (position - start)) / size - 1));
      focus = {
        x: coordinate(event.clientX, bounds.left, bounds.width),
        y: coordinate(event.clientY, bounds.top, bounds.height),
      };
    }
    function clearFocus() {
      focus = undefined;
    }
    // Input changes update the simulation target without resetting its frame clock.
    refresh.current = () => {
      if (document.hidden) return;
      if (preference?.matches || !window.requestAnimationFrame) paint(0);
    };
    svg.addEventListener("pointermove", pointer);
    svg.addEventListener("pointerleave", clearFocus);
    svg.addEventListener("pointercancel", clearFocus);
    if (preference?.addEventListener)
      preference.addEventListener("change", sync);
    else preference?.addListener?.(sync);
    document.addEventListener("visibilitychange", sync);
    sync();
    return () => {
      if (frame !== undefined) window.cancelAnimationFrame(frame);
      refresh.current = undefined;
      svg.removeEventListener("pointermove", pointer);
      svg.removeEventListener("pointerleave", clearFocus);
      svg.removeEventListener("pointercancel", clearFocus);
      if (preference?.removeEventListener)
        preference.removeEventListener("change", sync);
      else preference?.removeListener?.(sync);
      document.removeEventListener("visibilitychange", sync);
    };
  }, [stage, character, ready]);
  return arm;
}
