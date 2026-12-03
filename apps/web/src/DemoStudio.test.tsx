// @vitest-environment jsdom
import { useState } from "react";
import { act, cleanup, render, screen, within } from "@testing-library/react";
import userEvent from "@testing-library/user-event";
import { afterEach, expect, it, vi } from "vitest";
import { DemoStudio } from "./DemoStudio";
import type { AvatarCharacter } from "./avatar-cast";

// Exercise the legacy renderer even when video packs are installed.
vi.mock("./cast-video", async () => {
  const { cast3DIds } = await import("./cast3d-profiles");
  return { castMedia: Object.fromEntries(cast3DIds.map((id) => [id, {}])) };
});

vi.mock("./usePortraitReady", () => ({ usePortraitReady: () => "ready" }));
vi.mock("./usePortraitPose", () => ({ usePortraitPose: () => true }));
vi.mock("./CastModel3D", () => ({
  CastModel3D: ({ character }: { character: string }) => (
    <output data-testid="selected-model">{character}</output>
  ),
}));
const audio = vi.hoisted(() => ({
  report: undefined as
    ((level: number, brightness: number) => void) | undefined,
  close: vi.fn(async () => {}),
  play: vi.fn(() => new Promise(() => {})),
}));
vi.mock("../../diagnostics/player.mjs", () => ({
  Player: class {
    constructor(onLevel: (level: number, brightness: number) => void) {
      audio.report = onLevel;
    }
    async unlock() {}
    close = audio.close;
    play = audio.play;
  },
}));

afterEach(() => {
  cleanup();
  vi.clearAllMocks();
  vi.unstubAllGlobals();
});

function Studio() {
  const [character, setCharacter] = useState<AvatarCharacter>("isol");
  return <DemoStudio character={character} onCharacterChange={setCharacter} />;
}

it("shows both galleries immediately and focuses the preview across formats", async () => {
  const fetchClip = vi.fn(
    async (_url: string, _init: RequestInit) =>
      new Response(new ArrayBuffer(4)),
  );
  vi.stubGlobal("fetch", fetchClip);
  const user = userEvent.setup();
  render(<Studio />);
  const models = screen.getByRole("group", { name: "3D 캐릭터 선택" });
  const portraits = screen.getByRole("group", { name: "2D 캐릭터 선택" });
  const cards = within(models).getAllByRole("button");
  expect(cards).toHaveLength(6);
  expect(within(portraits).getAllByRole("button")).toHaveLength(3);
  expect(
    models.compareDocumentPosition(portraits) &
      Node.DOCUMENT_POSITION_FOLLOWING,
  ).toBeTruthy();
  for (const card of cards) {
    expect(within(card).getByAltText("").getAttribute("src")).toMatch(/\.webp/);
    expect(card.getAttribute("aria-pressed")).toBe("false");
  }
  expect(screen.queryByTestId("selected-model")).toBeNull();
  expect(screen.getByTestId("avatar-character")).toBeTruthy();
  expect(fetchClip).not.toHaveBeenCalled();

  const preview = screen.getByRole("region", {
    name: "이솔의 2D 대화 미리보기",
  });
  const announced: (string | null)[] = [];
  preview.addEventListener("focus", () =>
    announced.push(preview.getAttribute("aria-label")),
  );
  const scroll = vi.fn();
  preview.scrollIntoView = scroll;
  await user.click(screen.getByRole("button", { name: "인사말 듣기" }));
  const doyun = within(models).getByRole("button", { name: /도윤/ });
  await user.click(doyun);
  expect(screen.getByRole("region", { name: "도윤의 3D 대화 미리보기" })).toBe(
    preview,
  );
  expect((await screen.findByTestId("selected-model")).textContent).toBe(
    "doyun",
  );
  expect(fetchClip.mock.calls[0][1].signal?.aborted).toBe(true);
  expect(document.activeElement).toBe(preview);
  expect(within(models).getAllByRole("button", { pressed: true })).toEqual([
    doyun,
  ]);
  expect(within(portraits).queryAllByRole("button", { pressed: true })).toEqual(
    [],
  );
  await user.click(screen.getByRole("button", { name: "인사말 듣기" }));
  const hana = within(portraits).getByRole("button", { name: /하나/ });
  await user.click(hana);
  expect(screen.getByRole("region", { name: "하나의 2D 대화 미리보기" })).toBe(
    preview,
  );
  expect(announced).toEqual([
    "도윤의 3D 대화 미리보기",
    "하나의 2D 대화 미리보기",
  ]);
  expect(fetchClip.mock.calls[1][1].signal?.aborted).toBe(true);
  expect(screen.queryByTestId("selected-model")).toBeNull();
  expect(within(portraits).getAllByRole("button", { pressed: true })).toEqual([
    hana,
  ]);
  expect(within(models).queryAllByRole("button", { pressed: true })).toEqual(
    [],
  );
  expect(document.activeElement).toBe(preview);
  expect(scroll).toHaveBeenCalledTimes(2);
});

it("plays the selected character's sample locally and cancels it when leaving the character", async () => {
  const fetchClip = vi.fn(
    async (_url: string, _init: RequestInit) =>
      new Response(new ArrayBuffer(4)),
  );
  vi.stubGlobal("fetch", fetchClip);
  const user = userEvent.setup();
  const studio = render(<Studio />);
  expect(fetchClip).not.toHaveBeenCalled();

  const thread = screen.getByRole("log", { name: "샘플 대화" });
  expect(thread.textContent).toContain("나무 그늘에서");
  await user.click(screen.getByRole("button", { name: "자기소개 듣기" }));
  expect(fetchClip.mock.calls[0][0]).toContain("isol-intro");
  const messages = within(thread).getAllByRole("article");
  expect(messages).toHaveLength(2);
  expect(messages[0].textContent).toContain("자기소개해 줄래요?");
  expect(messages[1].textContent).toContain("작은 노트에 그려요");
  act(() => audio.report?.(0.55, 0.7));
  expect((screen.getByRole("meter") as HTMLMeterElement).value).toBe(0.55);
  expect(screen.getByTestId("avatar-character").dataset.gesture).toBe("nod");

  const card = within(
    screen.getByRole("group", { name: "2D 캐릭터 선택" }),
  ).getByRole("button", { name: /서린/ });
  await user.click(card);
  expect(fetchClip.mock.calls[0][1].signal?.aborted).toBe(true);
  expect(card.getAttribute("aria-pressed")).toBe("true");
  expect(
    within(screen.getByRole("log", { name: "샘플 대화" })).getByText("서린", {
      exact: true,
    }),
  ).toBeTruthy();
  await user.click(screen.getByRole("button", { name: "인사말 듣기" }));
  expect(fetchClip.mock.calls[1][0]).toContain("seorin-greeting");
  act(() => audio.report?.(0.55, 0.7));
  expect(screen.getByTestId("avatar-character").dataset.gesture).toBe("bow");
  studio.unmount();
  expect(fetchClip.mock.calls[1][1].signal?.aborted).toBe(true);
});

it("lets visitors try motion without requesting audio", async () => {
  const fetchClip = vi.fn();
  vi.stubGlobal("fetch", fetchClip);
  const user = userEvent.setup();
  render(<Studio />);
  await user.click(screen.getByRole("button", { name: "인사하기" }));
  expect(screen.getByTestId("avatar-character").dataset.gesture).toBe("bow");
  await user.click(screen.getByRole("button", { name: "손인사" }));
  expect(screen.getByTestId("avatar-character").dataset.gesture).toBe(
    "greeting",
  );
  await user.click(screen.getByRole("button", { name: "끄덕이기" }));
  expect(screen.getByTestId("avatar-character").dataset.gesture).toBe("nod");
  await user.click(screen.getByRole("button", { name: "갸웃하기" }));
  expect(screen.getByTestId("avatar-character").dataset.gesture).toBe("tilt");
  expect(fetchClip).not.toHaveBeenCalled();
});
