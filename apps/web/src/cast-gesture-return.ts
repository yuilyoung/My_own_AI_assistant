import { castMedia } from "./cast-video";
import { nextCastFrame } from "./cast-frame-clock";
import indices from "./cast-returns.json";
import type { MotionCue } from "./avatar-motion";

type Index = { fps: number; match: number[]; stop: number[] };
const byUrl = new Map<string, Index>();
for (const [actor, motions] of Object.entries(indices)) {
  const film = castMedia[actor as keyof typeof castMedia]?.film;
  if (!film) continue;
  for (const [motion, index] of Object.entries(motions)) {
    const url =
      film.motions[motion === "wave" ? "greeting" : (motion as MotionCue)];
    if (url) byUrl.set(url, index);
  }
}

export type GestureReturn = {
  video: HTMLVideoElement;
  start: number;
  end: number;
  fps: number;
};
export function matchReturn(
  video: HTMLVideoElement,
  url: string,
  presentedTime?: number,
): GestureReturn | undefined {
  const index = byUrl.get(url);
  if (
    !index ||
    video.ended ||
    video.readyState < HTMLMediaElement.HAVE_CURRENT_DATA
  )
    return;
  const frame = Math.min(
    index.match.length - 1,
    presentedTime === undefined || video.seeking
      ? Math.floor(video.currentTime * index.fps + 0.0001)
      : Math.round(presentedTime * index.fps),
  );
  const target = index.match[frame];
  if (target === undefined || target < 0) return;
  const start = target / index.fps,
    end = index.stop[frame] / index.fps;
  // A return must never hold the user hostage to a second network request.
  const buffered = video.buffered;
  for (let i = 0; i < buffered.length; i++) {
    if (
      buffered.start(i) <= start + 0.001 &&
      buffered.end(i) >= end + 1 / index.fps - 0.001
    )
      return { video, start, end, fps: index.fps };
  }
}

export function releaseVideo(video: HTMLVideoElement) {
  video.pause();
  video.removeAttribute("src");
  video.load();
}

/** Play only the existing silent take's matched return frames. The incoming
 * player's user activation was obtained on the click, and its audio is paused. */
export function playGestureReturn(
  take: GestureReturn,
  surface: HTMLSpanElement,
  complete: () => void,
) {
  const { video, start, end, fps } = take;
  const halfFrame = 0.5 / fps;
  const length = end - start;
  // For brief codas play at the filmed speed. Longer codas ease up and
  // settle back down near neutral, within the interaction latency budget.
  const cruise = Math.min(1.95, Math.max(1, length / 0.39));
  const still = surface.querySelector("canvas");
  let active = true;
  let painted = false;
  let cancelFrame = () => {};
  let timer = 0;
  const cancel = () => {
    if (!active) return;
    active = false;
    clearTimeout(timer);
    cancelFrame();
    video.removeEventListener("error", finish);
    video.removeEventListener("ended", finish);
    // Retain the currently displayed return pose during a slow incoming decode.
    if (painted && video.videoWidth && surface.isConnected) {
      const image = document.createElement("canvas");
      image.width = video.videoWidth;
      image.height = video.videoHeight;
      try {
        const ctx = image.getContext("2d");
        if (ctx) {
          ctx.drawImage(video, 0, 0);
          surface.replaceChildren(image);
        }
      } catch {
        /* Decoder evicted; the actor's current poster is available. */
      }
    }
    video.remove();
    releaseVideo(video);
  };
  function finish() {
    if (!active) return;
    cancel();
    complete();
  }
  const present = (time: number) => {
    if (!active) return;
    if (
      time >= start - halfFrame &&
      !video.seeking &&
      video.readyState >= HTMLMediaElement.HAVE_CURRENT_DATA
    ) {
      painted = true;
      still?.remove();
      const edge = Math.min(time - start, end - time);
      const t = Math.min(1, Math.max(0, edge / 0.055));
      const rate = 1 + (cruise - 1) * t * t * (3 - 2 * t);
      if (Math.abs(rate - video.playbackRate) > 0.01) video.playbackRate = rate;
      if (time >= end - halfFrame) {
        finish();
        return;
      }
    }
    cancelFrame = nextCastFrame(video, present);
  };
  video.removeAttribute("aria-label");
  video.setAttribute("aria-hidden", "true");
  video.dataset.gestureReturn = "true";
  video.muted = true;
  video.loop = false;
  surface.prepend(video);
  video.addEventListener("error", finish);
  video.addEventListener("ended", finish);
  // The best return is often the current frame. A redundant seek discards
  // the decoded queue and can flash the previous keyframe on a slow decoder.
  if (Math.abs(video.currentTime - start) > 1 / fps) video.currentTime = start;
  video.playbackRate = 1;
  timer = window.setTimeout(finish, 475);
  cancelFrame = nextCastFrame(video, present);
  void video.play().catch(finish);
  return cancel;
}
