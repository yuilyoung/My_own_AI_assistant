// @vitest-environment jsdom
import { afterEach, beforeAll, beforeEach, expect, it, vi } from "vitest";
import {
  act,
  cleanup,
  fireEvent,
  render,
  screen,
  waitFor,
  within,
} from "@testing-library/react";
import userEvent from "@testing-library/user-event";
import { DemoStudio } from "./DemoStudio";
import { App } from "./App";

vi.mock("./cast-video", async (original) => {
  const real = await original<typeof import("./cast-video")>();
  const castMedia = { ...real.castMedia };
  for (const id of ["isol", "hana", "seorin"] as const) {
    const files = Object.fromEntries(
      [
        "portrait.webp",
        "poster.webp",
        "idle.mp4",
        "greeting.mp4",
        "intro.mp4",
        "dialogue.mp4",
        "bow.mp4",
      ].map((name) => [`./cast-video/${id}/${name}`, `/test/${id}/${name}`]),
    );
    castMedia[id] = real.resolveCastMedia(id, files, {
      version: 1,
      character: id,
    });
  }
  return { ...real, castMedia };
});

vi.mock("./CastModel3D", () => ({
  CastModel3D: ({ character }: { character: string }) => (
    <output aria-label="3D 모델">{character}</output>
  ),
}));
vi.mock("./LiveCastPortrait", () => ({
  LiveCastPortrait: ({ name, level }: { name: string; level: number }) => (
    <output aria-label={name + " 음성 반응"}>{level}</output>
  ),
}));
const sound = vi.hoisted(() => ({
  play: vi.fn(() => new Promise<void>(() => {})),
  report: undefined as
    ((level: number, brightness: number) => void) | undefined,
}));
vi.mock("../../diagnostics/player.mjs", () => ({
  Player: class {
    constructor(report: typeof sound.report) {
      sound.report = report;
    }
    async unlock() {}
    async close() {}
    stop() {}
    play = sound.play;
  },
}));
vi.mock("./SubscriberPanel", () => ({
  SubscriberPanel: ({ onSpeechStart }: { onSpeechStart: () => void }) => (
    <button onClick={onSpeechStart}>회원 음성</button>
  ),
}));

beforeAll(async () => {
  // Load the same module App uses before measuring behavior of its controls.
  // Browser smoke still exercises the initial lazy-load boundary.
  await import("./CastStudio3D");
});

beforeEach(() => {
  vi.spyOn(HTMLMediaElement.prototype, "play").mockResolvedValue();
  vi.spyOn(HTMLMediaElement.prototype, "pause").mockImplementation(() => {});
  vi.spyOn(HTMLMediaElement.prototype, "load").mockImplementation(() => {});
});
afterEach(() => {
  cleanup();
  vi.unstubAllGlobals();
  vi.restoreAllMocks();
  vi.clearAllMocks();
});

function studio() {
  render(<DemoStudio character="seorin" onCharacterChange={() => {}} />);
  return userEvent.setup();
}
function currentVideo() {
  const video = document.querySelector("video");
  expect(video).toBeInstanceOf(HTMLVideoElement);
  return video!;
}

it("uses the reference card, a silent idle and a single muxed source for every spoken sample; cancels it on actor switch", async () => {
  const fetchApi = vi.fn();
  vi.stubGlobal("fetch", fetchApi);
  const user = studio();
  const initial = screen.getByRole("button", { name: /서린 30대 · 직장인/ });
  expect(initial.getAttribute("aria-pressed")).toBe("true");
  await screen.findByRole("button", { name: "대기 영상 일시 정지" });
  expect(currentVideo().getAttribute("src")).toBe("/test/seorin/idle.mp4");
  const card = screen.getByRole("button", { name: /이솔 20대 · 대학생/ });
  expect(card.querySelector("img")?.getAttribute("src")).toBe(
    "/test/isol/portrait.webp",
  );
  await user.click(card);
  await screen.findByRole("button", { name: "인사말 듣기" });
  const idle = currentVideo();
  expect(idle.muted && idle.loop && idle.playsInline).toBe(true);
  const actions = [
    ["인사말 듣기", "greeting"],
    ["자기소개 듣기", "intro"],
    ["대화 샘플 듣기", "dialogue"],
  ];
  for (const [label, file] of actions) {
    await user.click(screen.getByRole("button", { name: label }));
    const video = currentVideo();
    expect(video.getAttribute("src")).toBe(`/test/isol/${file}.mp4`);
    expect(video.muted || video.loop).toBe(false);
  }
  expect(fetchApi).not.toHaveBeenCalled();
  expect(sound.play).not.toHaveBeenCalled();
  const former = currentVideo();
  await user.click(
    screen.getByRole("button", { name: /하나 10대 · 고등학생/ }),
  );
  expect(vi.mocked(former.pause).mock.contexts).toContain(former);
  expect(former.getAttribute("src")).toBeNull();
  expect(screen.queryByRole("option", { name: "가상 소개팅" })).toBeNull();
  expect(currentVideo().getAttribute("src")).toBe("/test/hana/idle.mp4");
  fireEvent.ended(former);
  expect(currentVideo().getAttribute("src")).toBe("/test/hana/idle.mp4");
});

it("stops the film for the interactive 3D view and defaults to film on a new actor", async () => {
  const user = studio();
  await user.click(screen.getByRole("button", { name: /이솔 20대 · 대학생/ }));
  await user.click(
    await screen.findByRole("button", { name: "자기소개 듣기" }),
  );
  const former = currentVideo();
  await user.selectOptions(screen.getByLabelText("미리보기 형식"), "model");
  expect(former.getAttribute("src")).toBeNull();
  expect(screen.getByLabelText("3D 모델").textContent).toBe("isol");
  expect(
    screen.getByRole("region", { name: "이솔의 3D 대화 미리보기" }),
  ).toBeTruthy();
  await user.click(
    screen.getByRole("button", { name: /하나 10대 · 고등학생/ }),
  );
  expect(currentVideo().getAttribute("src")).toBe("/test/hana/idle.mp4");
  expect(
    screen.getByRole("region", { name: "하나의 영상 대화 미리보기" }),
  ).toBeTruthy();
});

it("plays only authored motion clips, keeps idle paused on return and switches to the live audio portrait for an unmatched spoken reply", async () => {
  const user = studio();
  await user.click(screen.getByRole("button", { name: /이솔 20대 · 대학생/ }));
  await user.click(
    await screen.findByRole("button", { name: "대기 영상 일시 정지" }),
  );
  expect(document.querySelector("video")).toBeNull();
  await user.click(screen.getByRole("button", { name: "인사하기" }));
  expect(currentVideo().getAttribute("src")).toBe("/test/isol/bow.mp4");
  expect(currentVideo().muted).toBe(true);
  expect(screen.queryByRole("button", { name: "손인사" })).toBeNull();
  fireEvent.ended(currentVideo());
  expect(document.querySelector("video")).toBeNull();
  await user.click(screen.getByRole("button", { name: "대화 샘플 듣기" }));
  const active = currentVideo();
  await user.click(screen.getByRole("button", { name: "회원 음성" }));
  expect(active.getAttribute("src")).toBeNull();
  expect(document.querySelector("video")).toBeNull();
  expect(screen.getByLabelText("이솔 음성 반응").textContent).toBe("0");
});

it("honors reduced motion while preserving the chosen clip's Korean audio and recovers from a failed video", async () => {
  vi.stubGlobal("matchMedia", () => ({
    matches: true,
    addEventListener() {},
    removeEventListener() {},
  }));
  const fetchSample = vi.fn(async () => new Response(new ArrayBuffer(4)));
  vi.stubGlobal("fetch", fetchSample);
  const user = studio();
  await user.click(screen.getByRole("button", { name: /이솔 20대 · 대학생/ }));
  await screen.findByRole("img", { name: "이솔 전신" });
  expect(document.querySelector("video")).toBeNull();
  await user.click(screen.getByRole("button", { name: "인사말 듣기" }));
  const active = currentVideo();
  expect(active.getAttribute("aria-hidden")).toBe("true");
  expect(active.muted).toBe(false);
  expect(screen.getByRole("img", { name: "이솔 전신" })).toBeTruthy();
  fireEvent.error(active);
  expect(screen.getByRole("alert").textContent).toContain(
    "영상을 재생할 수 없습니다",
  );
  expect(fetchSample).not.toHaveBeenCalled();
  await user.click(screen.getByRole("button", { name: "음성 샘플 듣기" }));
  await waitFor(() => expect(sound.play).toHaveBeenCalledOnce());
  expect(document.querySelector("video")).toBeNull();
});

it("opens the adult's silent footage in a paired date and limits the selector to adults", async () => {
  let deliverSpeech!: (response: Response) => void;
  vi.stubGlobal(
    "fetch",
    vi.fn(async (url: string) => {
      if (url.endsWith("/status"))
        return Response.json({
          llm: "demo",
          tts: "none",
          stt_enabled: false,
          model: null,
        });
      if (url.endsWith("/turns"))
        return Response.json({ id: "turn", status: "queued", segments: [] });
      if (url.endsWith("/turns/turn"))
        return Response.json({
          id: "turn",
          status: "completed",
          segments: [{ text: "오늘의 대답", audio_id: "reply" }],
        });
      if (url.endsWith("/audio/reply"))
        return new Promise<Response>((resolve) => {
          deliverSpeech = resolve;
        });
      return Response.json(url.endsWith("/sessions") ? { id: "demo" } : []);
    }),
  );
  const user = userEvent.setup();
  render(<App />);
  const paintedHana = "하나 17세 고등학생";
  await user.click(screen.getByRole("button", { name: paintedHana }));
  expect(document.querySelector("video")).toBeNull();
  fireEvent.change(screen.getByLabelText("연결 토큰"), {
    target: { value: "demo-token" },
  });
  await user.click(screen.getByRole("button", { name: "연결" }));
  await user.click(await screen.findByRole("button", { name: "가상 소개팅" }));
  await waitFor(() =>
    expect(currentVideo().getAttribute("src")).toBe("/test/seorin/idle.mp4"),
  );
  const select = screen.getByLabelText("캐릭터 표현");
  expect(
    within(select).queryByRole("option", { name: /하나|도윤/ }),
  ).toBeNull();
  const former = currentVideo();
  fireEvent.change(screen.getByLabelText("메시지"), {
    target: { value: "오늘 어땠어요?" },
  });
  await user.click(screen.getByRole("button", { name: "전송" }));
  await screen.findByText("오늘의 대답");
  expect(currentVideo()).toBe(former);
  await act(async () => deliverSpeech(new Response(new ArrayBuffer(4))));
  await waitFor(() => expect(sound.play).toHaveBeenCalledOnce());
  expect(document.querySelector("video")).toBeNull();
  act(() => sound.report?.(0.68, 0.4));
  expect(screen.getByLabelText("서린 음성 반응").textContent).toBe("0.68");
  await user.selectOptions(select, "isol");
  expect(screen.queryByLabelText("서린 음성 반응")).toBeNull();
  expect(currentVideo().getAttribute("src")).toBe("/test/isol/idle.mp4");
  expect(former.getAttribute("src")).toBeNull();
  await act(async () => {
    fireEvent(window, new Event("pagehide"));
  });
  expect(vi.mocked(former.pause).mock.contexts).toContain(currentVideo());
  await user.click(screen.getByRole("button", { name: /연결 해제/ }));
  expect(
    screen
      .getByRole("button", { name: paintedHana })
      .getAttribute("aria-pressed"),
  ).toBe("true");
  expect(document.querySelector("video")).toBeNull();
});
