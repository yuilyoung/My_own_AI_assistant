// @vitest-environment jsdom
import { afterEach, expect, it, vi } from "vitest";
import { matchReturn, playGestureReturn } from "./cast-gesture-return";

vi.mock("./cast-video", () => ({
  castMedia: { seorin: { film: { motions: { bow: "/bow.mp4" } } } },
}));
vi.mock("./cast-returns.json", () => ({
  default: {
    seorin: { bow: { fps: 60, match: [-1, 1, 2], stop: [-1, 5, 8] } },
  },
}));

afterEach(() => {
  vi.restoreAllMocks();
  vi.useRealTimers();
});

it("matches the composited 60fps pose and requires its full return to be buffered", () => {
  const video = document.createElement("video");
  let until = 0.2;
  Object.defineProperties(video, {
    readyState: { value: HTMLMediaElement.HAVE_CURRENT_DATA },
    buffered: { value: { length: 1, start: () => 0, end: () => until } },
  });
  video.currentTime = 2 / 60;
  const take = matchReturn(video, "/bow.mp4", 1 / 60);
  expect(take).toMatchObject({ start: 1 / 60, end: 5 / 60, fps: 60 });
  expect(matchReturn(video, "/bow.mp4")).toMatchObject({ start: 2 / 60 });
  until = 5 / 60;
  expect(matchReturn(video, "/bow.mp4", 1 / 60)).toBeUndefined();
});

it("continues contiguous footage at native speed without seeking or dropping the last frame", () => {
  vi.useFakeTimers();
  const video = document.createElement("video");
  let present!: VideoFrameRequestCallback;
  const seek = vi.fn();
  Object.defineProperties(video, {
    currentTime: { get: () => 0.2, set: seek },
    readyState: { value: HTMLMediaElement.HAVE_CURRENT_DATA },
    requestVideoFrameCallback: {
      value: (callback: VideoFrameRequestCallback) => {
        present = callback;
        return 1;
      },
    },
    cancelVideoFrameCallback: { value: vi.fn() },
    play: { value: vi.fn().mockResolvedValue(undefined) },
    pause: { value: vi.fn() },
    load: { value: vi.fn() },
  });
  const surface = document.createElement("span");
  surface.append(document.createElement("canvas"));
  const done = vi.fn();
  playGestureReturn({ video, start: 0.2, end: 0.3, fps: 60 }, surface, done);
  expect(seek).not.toHaveBeenCalled();
  present(0, { mediaTime: 0.2 } as VideoFrameCallbackMetadata);
  expect(surface.querySelector("canvas")).toBeNull();
  expect(video.playbackRate).toBe(1);
  present(100, { mediaTime: 0.3 - 1 / 60 } as VideoFrameCallbackMetadata);
  expect(done).not.toHaveBeenCalled();
  present(117, { mediaTime: 0.3 } as VideoFrameCallbackMetadata);
  expect(done).toHaveBeenCalledOnce();
  vi.runAllTimers();
  expect(done).toHaveBeenCalledOnce();
});

it("preserves the speed and ending of a long return after a delayed seek", () => {
  vi.useFakeTimers();
  const video = document.createElement("video");
  let present!: VideoFrameRequestCallback;
  Object.defineProperties(video, {
    readyState: { value: HTMLMediaElement.HAVE_CURRENT_DATA },
    requestVideoFrameCallback: {
      value: (callback: VideoFrameRequestCallback) => {
        present = callback;
        return 1;
      },
    },
    cancelVideoFrameCallback: { value: vi.fn() },
    play: { value: vi.fn().mockResolvedValue(undefined) },
    pause: { value: vi.fn() },
    load: { value: vi.fn() },
  });
  const done = vi.fn();
  playGestureReturn(
    { video, start: 1, end: 1.7, fps: 60 },
    document.createElement("span"),
    done,
  );
  vi.advanceTimersByTime(240);
  for (let i = 0; i <= 42; i++) {
    expect(done).not.toHaveBeenCalled();
    present(performance.now(), {
      mediaTime: 1 + i / 60,
    } as VideoFrameCallbackMetadata);
    expect(video.playbackRate).toBe(1);
    vi.advanceTimersByTime(1000 / 60);
    // Temporary decoding delays accumulate beyond the native 0.7s duration.
    if (i === 12 || i === 31) vi.advanceTimersByTime(150);
  }
  expect(done).toHaveBeenCalledOnce();
});
