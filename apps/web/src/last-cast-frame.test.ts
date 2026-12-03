// @vitest-environment jsdom
import { afterEach, expect, it, vi } from "vitest";
import { retainCastFrame } from "./last-cast-frame";

afterEach(() => {
  document.body.replaceChildren();
  vi.restoreAllMocks();
});

it("holds a decoded frame through interrupted loads and releases it only for the new player", () => {
  const surface = document.createElement("span");
  document.body.append(surface);
  const drawImage = vi.fn();
  vi.spyOn(HTMLCanvasElement.prototype, "getContext").mockImplementation(
    vi.fn().mockReturnValue({ drawImage }),
  );
  function player() {
    const video = document.createElement("video");
    let ready!: VideoFrameRequestCallback;
    Object.defineProperties(video, {
      videoWidth: { value: 384 },
      videoHeight: { value: 640 },
      requestVideoFrameCallback: {
        value: (cb: VideoFrameRequestCallback) => {
          ready = cb;
          return 1;
        },
      },
      cancelVideoFrameCallback: { value: vi.fn() },
    });
    const stop = retainCastFrame(video, surface);
    return {
      video,
      stop,
      ready: () => ready(0, {} as VideoFrameCallbackMetadata),
    };
  }
  const old = player();
  old.ready();
  old.stop();
  expect(drawImage).toHaveBeenCalledWith(old.video, 0, 0);
  const frame = surface.firstChild;
  expect(frame).toBeTruthy();
  const interrupted = player();
  interrupted.stop();
  interrupted.ready();
  expect(surface.firstChild).toBe(frame);
  const next = player();
  next.ready();
  expect(surface.firstChild).toBeNull();
  surface.remove();
  next.stop();
  expect(drawImage).toHaveBeenCalledTimes(1);
});

it("retains the prior picture when an interrupted fallback decoder never loads", () => {
  const surface = document.createElement("span");
  document.body.append(surface);
  const previous = document.createElement("canvas");
  surface.append(previous);
  const video = document.createElement("video");
  const stop = retainCastFrame(video, surface);
  stop();
  video.dispatchEvent(new Event("loadeddata"));
  expect(surface.firstChild).toBe(previous);

  const next = document.createElement("video");
  retainCastFrame(next, surface);
  next.dispatchEvent(new Event("loadeddata"));
  expect(surface.childElementCount).toBe(0);
});

it("leaves the current actor visible if the decoder has already discarded its frame", () => {
  const surface = document.createElement("span");
  document.body.append(surface);
  const video = document.createElement("video");
  Object.defineProperties(video, {
    videoWidth: { value: 384 },
    videoHeight: { value: 640 },
  });
  vi.spyOn(HTMLCanvasElement.prototype, "getContext").mockImplementation(
    vi.fn().mockReturnValue({
      drawImage() {
        throw new DOMException(
          "Decoder frame unavailable",
          "InvalidStateError",
        );
      },
    }),
  );
  const stop = retainCastFrame(video, surface);
  video.dispatchEvent(new Event("loadeddata"));
  expect(stop).not.toThrow();
  expect(surface.childElementCount).toBe(0);
});

it("reveals an already decoded fallback player after its silent return", () => {
  const surface = document.createElement("span");
  document.body.append(surface);
  surface.append(document.createElement("canvas"));
  const video = document.createElement("video");
  Object.defineProperty(video, "readyState", {
    value: HTMLMediaElement.HAVE_CURRENT_DATA,
  });
  let paint!: FrameRequestCallback;
  vi.spyOn(window, "requestAnimationFrame").mockImplementation((callback) => {
    paint = callback;
    return 1;
  });
  retainCastFrame(video, surface);
  expect(surface.childElementCount).toBe(1);
  paint(20);
  expect(surface.childElementCount).toBe(0);
});
