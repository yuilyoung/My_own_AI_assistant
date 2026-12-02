// @vitest-environment jsdom
import { useEffect, useState } from "react";
import { act, cleanup, render, screen } from "@testing-library/react";
import userEvent from "@testing-library/user-event";
import { afterEach, expect, it, vi } from "vitest";
import { DemoStudio } from "./DemoStudio";
import type { Cast3DId } from "./CastModel3D";

const player = vi.hoisted(() => ({
  close: vi.fn(async () => {}),
  modelReady: true,
  level: undefined as ((level: number, brightness: number) => void) | undefined,
}));

vi.mock("../../diagnostics/player.mjs", () => ({
  Player: class {
    constructor(update: typeof player.level) {
      player.level = update;
    }
    async unlock() {}
    play = () => new Promise<void>(() => {});
    close = player.close;
  },
}));
vi.mock("./CastModel3D", () => ({
  CastModel3D: ({
    character,
    level,
    onReadyChange,
  }: {
    character: string;
    level: number;
    onReadyChange: (ready: boolean) => void;
  }) => {
    useEffect(() => onReadyChange(player.modelReady), [onReadyChange]);
    return (
      <output data-testid="model">
        {character}/{level}
      </output>
    );
  },
}));
vi.mock("./SubscriberPanel", () => ({
  SubscriberPanel: ({
    onSpeechStart,
    onSpeechLevel,
    stopToken,
  }: {
    onSpeechStart: () => void;
    onSpeechLevel: (level: number, brightness: number) => void;
    stopToken: number;
  }) => (
    <button
      data-stop-token={stopToken}
      onClick={() => {
        onSpeechStart();
        onSpeechLevel(0.75, 0.4);
      }}
    >
      회원 음성
    </button>
  ),
}));

afterEach(() => {
  cleanup();
  player.modelReady = true;
  vi.unstubAllGlobals();
  vi.clearAllMocks();
});

function Studio() {
  const [model, setModel] = useState<Cast3DId | null>("isol");
  return (
    <DemoStudio
      character="isol"
      onCharacterChange={() => {}}
      model3D={model}
      onModel3DChange={setModel}
    />
  );
}

it("cancels the old sample and its late mouth updates on model switch and member playback", async () => {
  const fetchClip = vi.fn(
    async (_url: string, _init: RequestInit) =>
      new Response(new ArrayBuffer(4)),
  );
  vi.stubGlobal("fetch", fetchClip);
  const user = userEvent.setup();
  render(<Studio />);
  expect(
    await screen.findByRole("option", { name: "가상 소개팅" }),
  ).toBeTruthy();
  await user.click(screen.getByRole("button", { name: "대화 샘플 듣기" }));
  const stale = player.level;
  act(() => stale?.(0.45, 0.2));
  expect(screen.getByTestId("model").textContent).toBe("isol/0.45");
  await user.click(screen.getByRole("button", { name: /도윤 10대/ }));
  expect(fetchClip.mock.calls[0][1].signal?.aborted).toBe(true);
  expect(screen.queryByRole("option", { name: "가상 소개팅" })).toBeNull();
  act(() => stale?.(0.8, 0.5));
  expect(screen.getByTestId("model").textContent).toBe("doyun/0");
  await user.click(await screen.findByRole("button", { name: "인사말 듣기" }));
  await user.click(screen.getByRole("button", { name: "회원 음성" }));
  expect(fetchClip.mock.calls[1][1].signal?.aborted).toBe(true);
  expect(screen.getByTestId("model").textContent).toBe("doyun/0.75");
  const member = screen.getByRole("button", { name: "회원 음성" });
  const previousToken = Number(member.dataset.stopToken);
  await user.click(screen.getByRole("button", { name: "자기소개 듣기" }));
  expect(Number(member.dataset.stopToken)).toBeGreaterThan(previousToken);
  expect(screen.getByTestId("model").textContent).toBe("doyun/0");
});

it("lets visitors hear a sample while the 3D stage is unavailable", async () => {
  player.modelReady = false;
  const fetchClip = vi.fn(async () => new Response(new ArrayBuffer(4)));
  vi.stubGlobal("fetch", fetchClip);
  render(<Studio />);
  await userEvent
    .setup()
    .click(await screen.findByRole("button", { name: "인사말 듣기" }));
  expect(fetchClip).toHaveBeenCalledTimes(1);
});
