import { castMedia } from "./cast-video";
import indices from "./cast-returns.json";
import type { MotionCue } from "./avatar-motion";

type Index = { match: number[]; stop: number[] };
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
};
export function matchReturn(
  video: HTMLVideoElement,
  url: string,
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
    Math.round(video.currentTime * 30),
  );
  const target = index.match[frame];
  if (target === undefined || target < 0) return;
  const start = target / 30,
    end = index.stop[frame] / 30;
  // A return must never hold the user hostage to a second network request.
  for (let i = 0; i < video.buffered.length; i++) {
    if (
      video.buffered.start(i) <= start + 0.001 &&
      video.buffered.end(i) >= end - 0.001
    )
      return { video, start, end };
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
  const { video, start, end } = take;
  const still = surface.querySelector("canvas");
  let active = true;
  let painted = false;
  let frame = 0;
  let timer = 0;
  const native = typeof video.requestVideoFrameCallback === "function";
  const cancel = () => {
    if (!active) return;
    active = false;
    clearTimeout(timer);
    if (native) video.cancelVideoFrameCallback(frame);
    else cancelAnimationFrame(frame);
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
    if (time >= start - 1 / 30 && !video.seeking) {
      painted = true;
      still?.remove();
      if (time >= end - 1 / 30) {
        finish();
        return;
      }
    }
    schedule();
  };
  const schedule = () => {
    if (native)
      frame = video.requestVideoFrameCallback((_now, info) =>
        present(info.mediaTime),
      );
    else frame = requestAnimationFrame(() => present(video.currentTime));
  };
  video.removeAttribute("aria-label");
  video.setAttribute("aria-hidden", "true");
  video.dataset.gestureReturn = "true";
  video.muted = true;
  video.loop = false;
  surface.prepend(video);
  video.addEventListener("error", finish);
  video.addEventListener("ended", finish);
  video.currentTime = start;
  video.playbackRate = Math.min(2.5, Math.max(1, (end - start) / 0.305));
  timer = window.setTimeout(finish, 355);
  schedule();
  void video.play().catch(finish);
  return cancel;
}
