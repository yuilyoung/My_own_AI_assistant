// @vitest-environment jsdom
import { act, cleanup, render, screen } from "@testing-library/react";
import { afterEach, beforeEach, expect, it, vi } from "vitest";
import { fireEvent } from "@testing-library/react";
import tracking from "./cast-live/tracks.json";
import { LiveCastPortrait } from "./LiveCastPortrait";

vi.mock("./cast-video", () => ({
  castMedia: {
    isol: {
      film: {
        idle: "/isol/idle.mp4",
        motions: { nod: "/isol/nod.mp4", tilt: "/isol/tilt.mp4" },
      },
    },
    seorin: {},
  },
}));

beforeEach(() => {
  vi.spyOn(HTMLMediaElement.prototype, "play").mockResolvedValue(undefined);
  vi.spyOn(HTMLMediaElement.prototype, "pause").mockImplementation(() => {});
  vi.spyOn(HTMLMediaElement.prototype, "load").mockImplementation(() => {});
});

afterEach(() => {
  cleanup();
  vi.unstubAllGlobals();
  vi.restoreAllMocks();
});

it("drives only the selected person's registered mouth from reply energy", () => {
  let tick: FrameRequestCallback = () => {};
  vi.stubGlobal("requestAnimationFrame", (frame: FrameRequestCallback) => {
    tick = frame;
    return 1;
  });
  vi.stubGlobal("cancelAnimationFrame", () => {});
  const props = {
    actor: "isol" as const,
    name: "이솔",
    level: 0,
    brightness: 0.5,
  };
  const view = render(<LiveCastPortrait {...props} />);
  const portrait = screen.getByRole("img", { name: "이솔 전신" });
  const mouth = () => portrait.querySelector(".live-cast-mouth")!;
  const neutral = mouth().getAttribute("viewBox");
  view.rerender(<LiveCastPortrait {...props} level={0.9} />);
  act(() => {
    for (let frame = 1; frame <= 30; frame++)
      tick(performance.now() + frame * 17);
  });
  expect(mouth().getAttribute("viewBox")).not.toBe(neutral);
  view.rerender(<LiveCastPortrait {...props} level={0} />);
  expect(mouth().getAttribute("viewBox")).not.toBe(neutral);
  act(() => {
    for (let frame = 1; frame <= 35; frame++)
      tick(performance.now() + frame * 17);
  });
  expect(mouth().getAttribute("viewBox")).toBe(neutral);
  view.rerender(<LiveCastPortrait {...props} level={Number.NaN} />);
  expect(mouth().getAttribute("viewBox")).toBe(neutral);
  view.rerender(<LiveCastPortrait {...props} actor="seorin" name="서린" />);
  expect(
    screen
      .getByRole("img", { name: "서린 전신" })
      .getAttribute("data-live-portrait"),
  ).toBe("seorin");
});

it("anchors the live mouth to the presented frame, finishes a nod and recovers from a media failure", () => {
  let next: VideoFrameRequestCallback | undefined;
  const request = vi.fn((fn: VideoFrameRequestCallback) => {
    next = fn;
    return 5;
  });
  const cancel = vi.fn();
  Object.defineProperties(HTMLVideoElement.prototype, {
    requestVideoFrameCallback: { configurable: true, value: request },
    cancelVideoFrameCallback: { configurable: true, value: cancel },
  });
  try {
    const props = {
      actor: "isol" as const,
      name: "이솔",
      level: 0.8,
      brightness: 0.3,
    };
    const { container, unmount } = render(
      <LiveCastPortrait {...props} gesture="nod" />,
    );
    const v = container.querySelector("video")!;
    expect([v.dataset.liveTrack, v.muted, v.loop]).toEqual([
      "nod",
      true,
      false,
    ]);
    act(() => next?.(500, { mediaTime: 0.5 } as VideoFrameCallbackMetadata));
    expect(
      container.querySelector(".live-cast-anchor")?.getAttribute("transform"),
    ).toBe(
      "matrix(" +
        tracking.isol.nod.frames[Math.round(0.5 * tracking.isol.nod.fps)].join(
          " ",
        ) +
        ")",
    );
    fireEvent.ended(v);
    expect(v.hasAttribute("src")).toBe(false);
    const idle = container.querySelector("video")!;
    expect([idle.dataset.liveTrack, idle.loop]).toEqual(["idle", true]);
    fireEvent.error(idle);
    expect(container.querySelector("video")).toBeNull();
    expect(container.querySelector("img")).toBeTruthy();
    expect(
      container.querySelector(".live-cast-anchor")?.getAttribute("transform"),
    ).toBeNull();
    unmount();
    expect(cancel).toHaveBeenCalled();
  } finally {
    Reflect.deleteProperty(
      HTMLVideoElement.prototype,
      "requestVideoFrameCallback",
    );
    Reflect.deleteProperty(
      HTMLVideoElement.prototype,
      "cancelVideoFrameCallback",
    );
  }
});

it("keeps the head and mouth moving through cue updates and starts the next gesture at neutral", () => {
  const props = {
    actor: "isol" as const,
    name: "이솔",
    level: 0.7,
    brightness: 0.4,
  };
  const view = render(<LiveCastPortrait {...props} gesture="nod" />);
  const player = () => view.container.querySelector("video")!;
  const first = player();
  const mouth = view.container.querySelector(".live-cast-mouth");
  expect(first.dataset.liveTrack).toBe("nod");
  view.rerender(<LiveCastPortrait {...props} gesture="tilt" />);
  expect(player()).toBe(first);
  expect(view.container.querySelector(".live-cast-mouth")).toBe(mouth);
  fireEvent.ended(first);
  expect(player().dataset.liveTrack).toBe("tilt");
  fireEvent.ended(player());
  const idle = player();
  expect(idle.dataset.liveTrack).toBe("idle");
  view.rerender(<LiveCastPortrait {...props} gesture="point" />);
  expect(player()).toBe(idle);
});
