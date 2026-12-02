import { MathUtils, Mesh, Object3D } from "three";
import type { Cast3DId } from "./CastModel3D";
import { createNarrationMotion, type NarrationInput } from "./narration-motion";

export const movementStyle = {
  hana: "hana",
  isol: "isol",
  seorin: "seorin",
  doyun: "hana",
  jihu: "isol",
  hyeonu: "seorin",
} as const;

function joint(model: Object3D, name: string) {
  const node = model.getObjectByName(name);
  if (!node) throw new Error("Missing cast joint: " + name);
  return {
    node,
    position: node.position.clone(),
    scale: node.scale.clone(),
    rotation: node.rotation.clone(),
  };
}

type Joint = ReturnType<typeof joint>;

function rotate(joint: Joint, x: number, y: number, z: number) {
  joint.node.rotation.set(
    joint.rotation.x + x,
    joint.rotation.y + y,
    joint.rotation.z + z,
    joint.rotation.order,
  );
}

function eye(model: Object3D, side: "L" | "R") {
  return {
    pupil: joint(model, "Eye" + side),
    lid: joint(model, "Lid" + side),
    brow: joint(model, "Brow" + side),
  };
}

export function bindCastRig(model: Object3D, character: Cast3DId) {
  const torso = joint(model, "Torso");
  const head = joint(model, "Head");
  const neck = joint(model, "Neck");
  const mouth = joint(model, "Mouth");
  const mouthOpening = joint(model, "MouthOpen");
  const jawLip = joint(model, "JawLip");
  const eyes = [eye(model, "L"), eye(model, "R")];
  const shoulder = joint(model, "UpperArmR");
  const elbow = joint(model, "ForearmR");
  const wrist = joint(model, "HandR");
  const fingers = ["Index", "Middle", "Ring", "Pinky"].map((name) =>
    joint(model, name + "R"),
  );
  const thumb = joint(model, "ThumbR");
  const relaxedArm = joint(model, "UpperArmL");
  // GLTFLoader can split a facial surface into multiple primitive meshes.
  const surfaces: Mesh[] = [];
  model.getObjectByName("FaceSurface")?.traverse((object) => {
    if (
      object instanceof Mesh &&
      object.morphTargetDictionary &&
      object.morphTargetInfluences
    ) {
      surfaces.push(object);
    }
  });
  function expression(name: string, weight: number) {
    for (const surface of surfaces) {
      const index = surface.morphTargetDictionary![name];
      if (index !== undefined) surface.morphTargetInfluences![index] = weight;
    }
  }
  const motion = createNarrationMotion(
    movementStyle[character],
    character.charCodeAt(0),
  );
  const rad = MathUtils.degToRad;
  return function poseCast(
    dt: number,
    input: NarrationInput,
    reduced: boolean,
  ) {
    const pose = motion.advance(dt, { ...input, armReady: true });
    const active = reduced ? 0 : 1;
    const lift = active * pose.armLift;
    const blink = active * pose.blink;
    const voiced = input.level > 0 ? Math.min(1, pose.level * 1.8) : 0;
    const open = voiced * (input.lipShape?.aperture ?? 1);
    const round = voiced * (input.lipShape?.round ?? 1 - pose.brightness);
    const happy = input.emotion === "happy";
    const browAngle = {
      neutral: 0,
      happy: 0.045,
      concerned: -0.12,
      surprised: 0.065,
      thoughtful: -0.07,
      curious: 0.12,
    }[input.emotion];

    rotate(
      torso,
      rad(pose.torsoPitch) * active,
      rad(pose.headYaw) * 0.18 * active,
      -rad(pose.torsoAngle) * active,
    );
    torso.node.position.y = torso.position.y + pose.breath * 0.005 * active;
    rotate(
      neck,
      rad(pose.headPitch) * 0.22 * active,
      rad(pose.headYaw) * 0.24 * active,
      -rad(pose.neckAngle) * active,
    );
    rotate(
      head,
      rad(pose.headPitch) * 0.78 * active,
      rad(pose.headYaw) * 0.6 * active,
      -rad(pose.headAngle) * active,
    );

    for (const [index, { pupil, lid, brow }] of eyes.entries()) {
      pupil.node.position.x = pupil.position.x + pose.gazeX * 0.005 * active;
      pupil.node.position.y = pupil.position.y - pose.gazeY * 0.002 * active;
      lid.node.scale.y = lid.scale.y * (1 - 0.97 * blink) * (happy ? 0.93 : 1);
      brow.node.position.y =
        brow.position.y +
        (input.emotion === "surprised" ? 0.009 : 0) +
        pose.browLift * 0.004 * active;
      rotate(brow, 0, 0, (index === 0 ? 1 : -1) * browAngle);
    }

    expression("blinkL", blink);
    expression("blinkR", blink);
    expression("jawOpen", open);
    expression("round", round);
    expression("smile", happy ? 0.58 : 0);
    const browLift = Math.max(
      0,
      Math.min(
        1,
        pose.browLift * 0.4 + (input.emotion === "surprised" ? 0.6 : 0),
      ),
    );
    expression(
      "browRaiseL",
      browLift + (input.emotion === "curious" ? 0.25 : 0),
    );
    expression("browRaiseR", browLift);

    // Mouth interior and lower lip follow the same aperture as the facial surface.
    mouth.node.scale.y = mouth.scale.y * (1 + 0.22 * open);
    mouthOpening.node.scale.y = MathUtils.lerp(mouthOpening.scale.y, 1, open);
    jawLip.node.position.y = jawLip.position.y - 0.012 * open;
    mouth.node.scale.x =
      mouth.scale.x *
      ((happy ? 1.1 : 1) + (pose.brightness - 0.55) * 0.72 * open);

    const point = pose.armPose === "point";
    const bend = active * pose.elbowOpen;
    rotate(
      shoulder,
      -(point ? 0.68 : 0.26) * lift,
      0,
      -(point ? 0.72 : 0.76) * lift,
    );
    rotate(elbow, -0.3 * bend, 0, -(point ? 0.25 : 1.98) * bend);
    rotate(
      wrist,
      -0.12 * lift,
      rad(pose.palmYaw) * active,
      rad(pose.wristAngle) * active,
    );
    for (const [index, finger] of fingers.entries()) {
      const curl = point
        ? index === 0
          ? 0.85 * pose.fingerCurl * active
          : 1.4 * lift
        : 0.76 * pose.fingerCurl * active;
      const spread = point ? 0 : pose.fingerSplay * active;
      rotate(finger, -curl, 0, rad(spread) * (1.5 - index));
    }
    rotate(thumb, -0.3 * pose.fingerCurl * active, 0.18 * lift, -0.1 * lift);
    rotate(relaxedArm, 0.02 * active * pose.breath, 0, 0.045 * lift);
    return { mouthOpen: open, armLift: lift };
  };
}
