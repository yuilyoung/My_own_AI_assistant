import { MathUtils, PerspectiveCamera, Vector3, type Object3D } from "three";

/** Frame the complete body or a waist-up rig; keep gaze independent of orbit. */
export function createPortraitCamera(canvas: HTMLCanvasElement) {
  const camera = new PerspectiveCamera(28, 1, 0.05, 12);
  const distance = 3.5;
  const homeAngle = 3;
  let yaw = homeAngle;
  let room = 0;
  let bodyHeight = 0;
  let close = false;
  const handPosition = new Vector3();
  const scenery = canvas.parentElement?.querySelector<HTMLImageElement>(
    ".cast-model-view__scenery",
  );
  let hand: Object3D | undefined;
  let drag: { id: number; x: number; angle: number } | undefined;
  function aim(degrees: number) {
    const limit = bodyHeight ? 180 : 22;
    yaw = MathUtils.clamp(degrees, -limit, limit);
    const radians = MathUtils.degToRad(yaw);
    const sin = Math.sin(radians);
    const cos = Math.cos(radians);
    // Reframe on the hand's side only. Preserve the headroom while the
    // forearm reaches out, then return to the closer conversational frame.
    const centerX = bodyHeight ? 0 : -0.035 - 0.55 * room;
    const halfHeight = bodyHeight
      ? bodyHeight *
        (close ? 0.17 : 0.56) *
        Math.max(1, (close ? 0.78 : 0.58) / camera.aspect)
      : Math.max(0.68, (0.67 + 0.45 * room) / camera.aspect);
    const eyeLine = bodyHeight
      ? bodyHeight * (close ? 0.88 : 0.5)
      : Math.max(1.11, 2.04 - halfHeight);
    camera.fov = MathUtils.radToDeg(2 * Math.atan(halfHeight / distance));
    camera.updateProjectionMatrix();
    camera.position.set(
      centerX * cos + distance * sin,
      eyeLine + 0.03,
      -centerX * sin + distance * cos,
    );
    camera.lookAt(centerX * cos, eyeLine, -centerX * sin);
    // A photographed room behind the subject moves less than the foreground.
    // Keep spare crop at the sides for the full orbit and zoom out with the lens.
    if (scenery) {
      const horizontal = (bodyHeight ? 4 : 16) * sin + 4 * room;
      const vertical = -3 * room;
      const scale = bodyHeight
        ? close
          ? 1.54
          : 1.1
        : Math.max(1.18, Math.min(1.45, 1 / halfHeight));
      scenery.style.transform = `translate(${horizontal}%, ${vertical}%) scale(${scale})`;
    }
    canvas.dataset.cameraYaw = yaw.toFixed(1);
  }
  function start(event: PointerEvent) {
    if (!event.isPrimary || event.button !== 0) return;
    drag = { id: event.pointerId, x: event.clientX, angle: yaw };
    canvas.setPointerCapture(event.pointerId);
  }
  function move(event: PointerEvent) {
    if (drag?.id !== event.pointerId) return;
    aim(
      drag.angle -
        ((event.clientX - drag.x) / Math.max(1, canvas.clientWidth)) *
          (bodyHeight ? 160 : 65),
    );
  }
  function finish() {
    drag = undefined;
  }
  function reset() {
    aim(homeAngle);
  }
  function key(event: KeyboardEvent) {
    if (!["ArrowLeft", "ArrowRight", "Home"].includes(event.key)) return;
    event.preventDefault();
    aim(
      event.key === "Home"
        ? homeAngle
        : yaw + (event.key === "ArrowLeft" ? -7 : 7),
    );
  }
  canvas.addEventListener("pointerdown", start);
  canvas.addEventListener("pointermove", move);
  canvas.addEventListener("lostpointercapture", finish);
  canvas.addEventListener("dblclick", reset);
  canvas.addEventListener("keydown", key);
  reset();
  return {
    camera,
    reset,
    fitBody(height: number) {
      bodyHeight = height;
      close = false;
      aim(homeAngle);
    },
    setClose(value: boolean) {
      close = value;
      aim(yaw);
    },
    followHand(joint: Object3D | undefined) {
      hand = joint;
      room = 0;
      aim(yaw);
    },
    frameHand(dt: number) {
      if (!hand || bodyHeight) return;
      hand.getWorldPosition(handPosition);
      const angle = MathUtils.degToRad(yaw);
      const projectedX =
        handPosition.x * Math.cos(angle) - handPosition.z * Math.sin(angle);
      const depth =
        handPosition.x * Math.sin(angle) + handPosition.z * Math.cos(angle);
      // Include the palm, fingertips and lag from the damped camera.
      const leftEdge = ((-projectedX + 0.23) * distance) / (distance - depth);
      const needed = Math.max(0, leftEdge - 0.65);
      const next = MathUtils.damp(room, needed, needed > room ? 27 : 9, dt);
      if (Math.abs(next - room) < 0.0001) return;
      room = next;
      aim(yaw);
    },
    resize(aspect: number) {
      camera.aspect = aspect;
      aim(yaw);
    },
    dispose() {
      canvas.removeEventListener("pointerdown", start);
      canvas.removeEventListener("pointermove", move);
      canvas.removeEventListener("lostpointercapture", finish);
      canvas.removeEventListener("dblclick", reset);
      canvas.removeEventListener("keydown", key);
    },
  };
}
