import { createContext, type RefObject } from "react";
import { nextCastFrame } from "./cast-frame-clock";

// A stage belongs to one actor. Its normal and speech players share the last
// presented picture, while each still owns and releases its own media resource.
export const CastFrameSurface =
  createContext<RefObject<HTMLSpanElement | null> | null>(null);

const loopPhase = new WeakMap<
  HTMLCanvasElement,
  { url: string; time: number }
>();

export function retainCastFrame(
  video: HTMLVideoElement,
  surface?: HTMLSpanElement | null,
  onFrame?: (mediaTime: number) => void,
) {
  if (!surface && !onFrame) return () => {};
  let lastPresented: number | undefined;
  let active = true;
  let presented = false;
  let cancelFrame = () => {};
  const still = surface?.firstElementChild;
  const previous =
    still instanceof HTMLCanvasElement ? loopPhase.get(still) : undefined;
  // A live reply and the ordinary idle can use the very same breathing take.
  // Continue from the picture on screen instead of restarting its first pose.
  const resume = video.loop && previous?.url === video.src ? previous.time : 0;
  let positioned = !resume;
  const position = () => {
    if (!positioned) {
      video.currentTime = resume;
      positioned = true;
    }
  };
  if (!positioned) {
    video.addEventListener("loadedmetadata", position, { once: true });
    if (video.readyState >= HTMLMediaElement.HAVE_METADATA) position();
  }
  const ready = () => {
    if (!active || presented || !positioned || video.seeking) return;
    presented = true;
    surface?.replaceChildren();
  };
  const follow = (time: number, decoded: boolean) => {
    if (!active) return;
    // Some decoders queue frame zero before a loadedmetadata seek completes.
    const atResume =
      !resume ||
      time >= resume - 0.025 ||
      (resume >= video.duration - 0.1 && video.currentTime < 0.1);
    if (
      (decoded || video.readyState >= HTMLMediaElement.HAVE_CURRENT_DATA) &&
      (presented || atResume)
    ) {
      ready();
      if (presented) {
        lastPresented = time;
        onFrame?.(time);
      }
    }
    if (onFrame || video.loop || !presented)
      cancelFrame = nextCastFrame(video, follow);
  };
  if (
    typeof video.requestVideoFrameCallback !== "function" ||
    typeof video.cancelVideoFrameCallback !== "function"
  ) {
    video.addEventListener("loadeddata", ready);
    video.addEventListener("seeked", ready);
  }
  cancelFrame = nextCastFrame(video, follow);
  return () => {
    active = false;
    cancelFrame();
    video.removeEventListener("loadedmetadata", position);
    video.removeEventListener("loadeddata", ready);
    video.removeEventListener("seeked", ready);
    if (
      !presented ||
      !surface?.isConnected ||
      surface.childElementCount ||
      !video.videoWidth ||
      !video.videoHeight
    )
      return;
    const still = document.createElement("canvas");
    still.width = video.videoWidth;
    still.height = video.videoHeight;
    const context = still.getContext("2d");
    if (!context) return;
    try {
      context.drawImage(video, 0, 0);
    } catch {
      // A decoder may already have discarded its last frame after a media error.
      return;
    }
    if (video.loop && video.src && Number.isFinite(video.currentTime))
      loopPhase.set(still, {
        url: video.src,
        time: lastPresented ?? video.currentTime,
      });
    surface.replaceChildren(still);
  };
}
