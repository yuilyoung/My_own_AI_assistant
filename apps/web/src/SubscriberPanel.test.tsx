// @vitest-environment jsdom
import { cleanup, render, screen, waitFor } from "@testing-library/react";
import userEvent from "@testing-library/user-event";
import { afterEach, expect, it, vi } from "vitest";
import { SubscriberPanel } from "./SubscriberPanel";

afterEach(() => {
  cleanup();
  vi.unstubAllGlobals();
});

it("opens private history only after buyer authentication and clears it on disconnect", async () => {
  const user = userEvent.setup();
  const key = "buyer-key-test";
  const remote = vi.fn(async (url: string, init: RequestInit) => {
    expect(new Headers(init.headers).get("authorization")).toBe(
      "Bearer " + key,
    );
    if (url.endsWith("/me"))
      return Response.json({
        active: true,
        expires: new Date(Date.now() + 60_000).toISOString(),
        service: "claude",
        dialogue_available: true,
        speech_available: true,
      });
    if (
      url === "/api/subscribers/dialogue/companion/seorin" &&
      init.method === "GET"
    )
      return Response.json([]);
    expect(url).toBe("/api/subscribers/dialogue/companion/isol");
    if (init.method === "POST") {
      const body = JSON.parse(init.body as string);
      return Response.json({
        request_id: body.request_id,
        question: body.text,
        answer: "야외 전시회는 어때요?",
        style: body.style,
      });
    }
    return Response.json([]);
  });
  vi.stubGlobal("fetch", remote);
  const { rerender } = render(
    <SubscriberPanel character="isol" mode="companion" />,
  );
  expect(remote).not.toHaveBeenCalled();
  await user.click(screen.getByText("월 이용권 · 확장 대화"));
  await user.type(screen.getByLabelText("구매자 이용권 키"), key);
  await user.click(screen.getByRole("button", { name: "이용권 연결" }));
  expect(
    await screen.findByText(
      /최근 대화 기록이 Claude Code를 통해 Anthropic으로 전송/,
    ),
  ).toBeTruthy();
  await user.selectOptions(
    await screen.findByLabelText("대화 스타일"),
    "bright",
  );
  await user.type(screen.getByLabelText("구독 대화"), "뭐 할까요?");
  await user.click(screen.getByRole("button", { name: "보내기" }));
  expect(await screen.findByText("야외 전시회는 어때요?")).toBeTruthy();
  expect(screen.getByRole("button", { name: "경쾌하게 듣기" })).toBeTruthy();
  rerender(<SubscriberPanel character="seorin" mode="companion" />);
  await waitFor(() =>
    expect(
      remote.mock.calls.some(([url]) => url.endsWith("/companion/seorin")),
    ).toBe(true),
  );
  expect(screen.queryByText("야외 전시회는 어때요?")).toBeNull();
  expect(
    screen.getByText("월 이용권 · 확장 대화").closest("details")?.open,
  ).toBe(true);
  await user.click(
    await screen.findByRole("button", { name: "이용권 연결 해제" }),
  );
  await waitFor(() =>
    expect(screen.queryByText("야외 전시회는 어때요?")).toBeNull(),
  );
  expect(
    (screen.getByLabelText("구매자 이용권 키") as HTMLInputElement).value,
  ).toEqual("");
});
