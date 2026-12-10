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

it("continues a shared breathing take across live speech and hides its initial seek frame", () => {
  const surface = document.createElement("span");
  document.body.append(surface);
  vi.spyOn(HTMLCanvasElement.prototype, "getContext").mockImplementation(
    vi.fn().mockReturnValue({ drawImage: vi.fn() }),
  );
  const old = document.createElement("video");
  Object.defineProperties(old, {
    videoWidth: { value: 384 },
    videoHeight: { value: 640 },
  });
  old.src = "/seorin/idle.mp4";
  old.loop = true;
  old.currentTime = 1.25;
  const hold = retainCastFrame(old, surface);
  old.dispatchEvent(new Event("loadeddata"));
  hold();
  const still = surface.firstChild;
  expect(still).toBeInstanceOf(HTMLCanvasElement);

  const next = document.createElement("video");
  let present!: VideoFrameRequestCallback;
  Object.defineProperties(next, {
    duration: { value: 4 },
    requestVideoFrameCallback: {
      value: (callback: VideoFrameRequestCallback) => {
        present = callback;
        return 1;
      },
    },
    cancelVideoFrameCallback: { value: vi.fn() },
  });
  next.src = "/seorin/idle.mp4";
  next.loop = true;
  const release = retainCastFrame(next, surface);
  next.dispatchEvent(new Event("loadedmetadata"));
  expect(next.currentTime).toBe(1.25);
  present(0, { mediaTime: 0 } as VideoFrameCallbackMetadata);
  expect(surface.firstChild).toBe(still);
  present(16, { mediaTime: 1.25 } as VideoFrameCallbackMetadata);
  expect(surface.childElementCount).toBe(0);
  release();
});

it("continues tracking and cancels the animation clock if native callbacks disappear mid-playback", () => {
  const video = document.createElement("video");
  const surface = document.createElement("span");
  video.loop = true;
  let native!: VideoFrameRequestCallback;
  let paint!: FrameRequestCallback;
  const request = vi.fn((callback: VideoFrameRequestCallback) => {
    native = callback;
    return 9;
  });
  Object.defineProperties(video, {
    requestVideoFrameCallback: { configurable: true, value: request },
    cancelVideoFrameCallback: { configurable: true, value: vi.fn() },
    readyState: { value: HTMLMediaElement.HAVE_CURRENT_DATA },
  });
  vi.spyOn(window, "requestAnimationFrame").mockImplementation((callback) => {
    paint = callback;
    return 12;
  });
  const cancelPaint = vi.spyOn(window, "cancelAnimationFrame");
  const observe = vi.fn();
  const release = retainCastFrame(video, surface, observe);
  Object.defineProperty(video, "requestVideoFrameCallback", {
    value: undefined,
  });
  Object.defineProperty(video, "cancelVideoFrameCallback", {
    value: undefined,
  });
  native(0, { mediaTime: 0.1 } as VideoFrameCallbackMetadata);
  video.currentTime = 0.15;
  paint(150);
  expect(observe.mock.calls).toEqual([[0.1], [0.15]]);
  release();
  expect(cancelPaint).toHaveBeenCalledWith(12);
});
