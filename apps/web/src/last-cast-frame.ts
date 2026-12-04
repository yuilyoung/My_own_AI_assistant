import { createContext, type RefObject } from "react";

// A stage belongs to one actor. Its normal and speech players share the last
// presented picture, while each still owns and releases its own media resource.
export const CastFrameSurface =
  createContext<RefObject<HTMLSpanElement | null> | null>(null);

export function retainCastFrame(
  video: HTMLVideoElement,
  surface?: HTMLSpanElement | null,
) {
  if (!surface) return () => {};
  let active = true;
  let presented = false;
  const ready = () => {
    if (!active || presented) return;
    presented = true;
    surface.replaceChildren();
  };
  const native = typeof video.requestVideoFrameCallback === "function";
  const frame = native ? video.requestVideoFrameCallback(ready) : undefined;
  let paint: number | undefined;
  if (!native) {
    video.addEventListener("loadeddata", ready, { once: true });
    // The incoming shot may have decoded while the preceding gesture finished.
    if (video.readyState >= HTMLMediaElement.HAVE_CURRENT_DATA)
      paint = requestAnimationFrame(ready);
  }
  return () => {
    active = false;
    if (frame !== undefined) video.cancelVideoFrameCallback(frame);
    if (paint !== undefined) cancelAnimationFrame(paint);
    video.removeEventListener("loadeddata", ready);
    if (
      !presented ||
      !surface.isConnected ||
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
    surface.replaceChildren(still);
  };
}
