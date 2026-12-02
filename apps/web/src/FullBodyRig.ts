import {
  AnimationMixer,
  AnimationClip,
  Group,
  LoopOnce,
  LoopRepeat,
  MathUtils,
  Mesh,
  Quaternion,
  Vector3,
} from "three";
import { createNarrationMotion, type NarrationInput } from "./narration-motion";
import type { AvatarCharacter } from "./avatar-cast";

/** The imported clips animate the skeleton only. Face and eyes follow the live conversation clock. */
export function bindFullBodyRig(
  root: Group,
  clips: AnimationClip[],
  style: AvatarCharacter,
) {
  const mixer = new AnimationMixer(root);
  const actions = new Map(
    clips.map((clip) => [clip.name, mixer.clipAction(clip)]),
  );
  for (const name of ["idle", "wave", "bow", "point", "tilt", "nod", "speak"]) {
    if (!actions.has(name)) throw new Error(`Missing body action: ${name}`);
  }
  const face = new Map<string, { weights: number[]; index: number }[]>();
  root.traverse((node) => {
    if (
      !(node instanceof Mesh) ||
      !node.morphTargetDictionary ||
      !node.morphTargetInfluences
    )
      return;
    for (const [name, index] of Object.entries(node.morphTargetDictionary)) {
      const destinations = face.get(name) ?? [];
      destinations.push({ weights: node.morphTargetInfluences, index });
      face.set(name, destinations);
    }
  });
  if (!face.has("jawOpen")) throw new Error("Missing articulated jaw");
  function setFace(name: string, weight: number) {
    for (const target of face.get(name) ?? [])
      target.weights[target.index] = weight;
  }
  const arms = ["UpperArmR", "UpperArmL"].flatMap((name) => {
    const joint = root.getObjectByName(name);
    return joint ? [{ joint, neutral: joint.quaternion.clone() }] : [];
  });
  const hips = root.getObjectByName("Hips");
  const neck = root.getObjectByName("Neck");
  const hipPosition = new Vector3();
  const trunk = new Vector3();
  const rootRotation = new Quaternion();
  function inclination() {
    if (!hips || !neck) return 0;
    neck.getWorldPosition(trunk).sub(hips.getWorldPosition(hipPosition));
    trunk.applyQuaternion(root.getWorldQuaternion(rootRotation).invert());
    return MathUtils.radToDeg(Math.atan2(trunk.z, trunk.y));
  }
  const neutralInclination = inclination();
  const motion = createNarrationMotion(style);
  const track = {
    idle: "idle",
    greeting: "wave",
    bow: "bow",
    point: "point",
    tilt: "tilt",
    nod: "nod",
  } as const;
  let playing = "";
  let previousCue: unknown;
  let previousGesture: NarrationInput["gesture"] | undefined;
  let speechHold = 0;
  let atRest = false;

  function begin(name: string, transition = 0.13) {
    const next = actions.get(name)!;
    const previous = actions.get(playing);
    if (previous && previous !== next) previous.fadeOut(transition);
    const loop = name === "idle" || name === "speak";
    next.reset().setLoop(loop ? LoopRepeat : LoopOnce, loop ? Infinity : 1);
    next.clampWhenFinished = !loop;
    if (previous && transition) next.fadeIn(transition);
    next.play();
    playing = name;
  }
  mixer.addEventListener("finished", (event) => {
    if (actions.get(playing) === event.action)
      begin(speechHold > 0 ? "speak" : "idle");
  });
  return (dt: number, input: NarrationInput, reduced: boolean) => {
    const pose = motion.advance(dt, { ...input, armReady: true });
    speechHold = input.level > 0.035 ? 0.32 : Math.max(0, speechHold - dt);
    const rest = speechHold > 0 ? "speak" : "idle";
    if (reduced) {
      if (!atRest) {
        mixer.stopAllAction();
        begin("idle", 0);
        mixer.update(0);
        atRest = true;
      }
      previousGesture = undefined;
    } else {
      if (input.gesture !== previousGesture || input.cueToken !== previousCue) {
        begin(input.gesture === "idle" ? rest : track[input.gesture]);
        previousGesture = input.gesture;
        previousCue = input.cueToken;
      } else if (
        (playing === "idle" || playing === "speak") &&
        playing !== rest
      ) {
        begin(rest);
      }
      mixer.update(dt);
      atRest = false;
    }
    const voiced = input.level > 0 ? Math.min(1, pose.level * 1.8) : 0;
    const open = voiced * (input.lipShape?.aperture ?? 1);
    const round = voiced * (input.lipShape?.round ?? 1 - pose.brightness);
    setFace("jawOpen", open * 0.68);
    setFace("mouthFunnel", round * 0.62);
    setFace("mouthPucker", round * 0.3);
    setFace(
      "mouthClose",
      voiced * (1 - (input.lipShape?.aperture ?? 1)) * 0.55,
    );
    const closed = voiced * (1 - (input.lipShape?.aperture ?? 1));
    const torsoInclination = inclination() - neutralInclination;
    // The rig has horizontal gaze targets. As the head pitches to the floor,
    // settle the eyes on its forward line, then restore normal eye contact.
    const bowFocus =
      playing === "bow" ? MathUtils.smoothstep(torsoInclination, 2, 18) : 0;
    const gaze =
      MathUtils.clamp(pose.gazeX * 0.32, -0.45, 0.45) * (1 - bowFocus);
    for (const side of ["L", "R"] as const) {
      const towards = side === "L" ? gaze : -gaze;
      setFace("mouthPress_" + side, closed * 0.36);
      setFace("mouthLowerDown_" + side, open * 0.25);
      setFace("eyeLookIn_" + side, Math.max(0, towards));
      setFace("eyeLookOut_" + side, Math.max(0, -towards));
      setFace("eyeBlink_" + side, reduced ? 0 : pose.blink);
      setFace("mouthSmile_" + side, input.emotion === "happy" ? 0.26 : 0);
      setFace(
        "browInnerUp_" + side,
        MathUtils.clamp(
          pose.browLift * 0.28 + (input.emotion === "surprised" ? 0.3 : 0),
          0,
          1,
        ),
      );
    }
    const lift =
      !reduced && (playing === "wave" || playing === "point")
        ? Math.min(
            1,
            Math.max(
              0,
              ...arms.map(({ joint, neutral }) =>
                joint.quaternion.angleTo(neutral),
              ),
            ),
          )
        : 0;
    return { mouthOpen: open * 0.68, armLift: lift, torsoInclination };
  };
}
