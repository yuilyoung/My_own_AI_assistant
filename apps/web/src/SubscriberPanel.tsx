import { useCallback, useEffect, useRef, useState } from "react";
import type { FormEvent } from "react";
import { Player } from "../../diagnostics/player.mjs";

import type { Cast3DId } from "./CastModel3D";
import type { Mode, ServiceId } from "./gateway";
type Style = "bright" | "calm";
type Exchange = {
  request_id: string;
  question: string;
  answer: string;
  style: Style;
};
type Membership = {
  active: boolean;
  expires: string;
  dialogue_available: boolean;
  speech_available: boolean;
  service: ServiceId;
};
type Props = {
  character: Cast3DId;
  mode?: Mode;
  stopToken?: number;
  onSpeechStart?: () => void;
  onSpeechLevel?: (level: number, brightness?: number) => void;
  onSpeechEnd?: () => void;
};

// Keep a buyer connected across model switches in this tab. Reload clears the key.
let sessionKey = "";
let panelWasOpen = false;
const styleLabels = { calm: "차분하게", bright: "경쾌하게" };

async function request(
  key: string,
  path: string,
  signal: AbortSignal,
  body?: object,
) {
  const response = await fetch("/api/subscribers/" + path, {
    method: body ? "POST" : "GET",
    signal,
    cache: "no-store",
    headers: {
      Authorization: "Bearer " + key,
      ...(body ? { "Content-Type": "application/json" } : {}),
    },
    body: body ? JSON.stringify(body) : undefined,
  });
  if (!response.ok) {
    if (response.status === 401)
      throw new Error("월 이용권 키를 확인해 주세요.");
    const data = await response.json().catch(() => null);
    throw new Error(
      typeof data?.detail === "string"
        ? data.detail
        : "구독 서버에 연결할 수 없습니다.",
    );
  }
  return response;
}

export function SubscriberPanel(props: Props) {
  return (
    <SubscriberConversation
      key={props.character + "/" + props.mode}
      {...props}
    />
  );
}

function SubscriberConversation({
  character,
  mode = "assistant",
  stopToken,
  ...events
}: Props) {
  const [key, setKey] = useState(sessionKey);
  const [expanded, setExpanded] = useState(Boolean(sessionKey) && panelWasOpen);
  const [membership, setMembership] = useState<Membership | null>(null);
  const [rows, setRows] = useState<Exchange[]>([]);
  const [draft, setDraft] = useState("");
  const [style, setStyle] = useState<Style>("calm");
  const [busy, setBusy] = useState(false);
  const [error, setError] = useState("");
  const [speaking, setSpeaking] = useState(false);
  const pending = useRef<AbortController | null>(null);
  const playback = useRef<{
    player: Player;
    controller: AbortController;
  } | null>(null);
  const previousAttempt = useRef<{
    text: string;
    style: Style;
    id: string;
  } | null>(null);
  const callbacks = useRef(events);
  useEffect(() => {
    callbacks.current = events;
  });
  const path = "dialogue/" + mode + "/" + character;
  const stopSpeech = useCallback(() => {
    const current = playback.current;
    if (!current) return;
    playback.current = null;
    current.controller.abort();
    void current.player.close().catch(() => {});
    callbacks.current.onSpeechLevel?.(0, 0.5);
    callbacks.current.onSpeechEnd?.();
    setSpeaking(false);
  }, []);
  useEffect(() => {
    stopSpeech();
  }, [stopToken, stopSpeech]);
  useEffect(
    () => () => {
      pending.current?.abort();
      stopSpeech();
    },
    [stopSpeech],
  );

  useEffect(() => {
    if (!membership?.active) return;
    const until = new Date(membership.expires).getTime();
    let timer: number;
    const expire = () => {
      const remaining = until - Date.now();
      if (remaining > 0) {
        timer = window.setTimeout(expire, Math.min(remaining, 2_147_000_000));
      } else {
        pending.current?.abort();
        stopSpeech();
        setMembership({ ...membership, active: false });
        setRows([]);
        setBusy(false);
      }
    };
    expire();
    return () => clearTimeout(timer);
  }, [membership, stopSpeech]);

  const connect = useCallback(
    async (credential: string) => {
      pending.current?.abort();
      const controller = new AbortController();
      pending.current = controller;
      setBusy(true);
      setError("");
      try {
        const value: Membership = await (
          await request(credential, "me", controller.signal)
        ).json();
        const records: Exchange[] = value.active
          ? await (await request(credential, path, controller.signal)).json()
          : [];
        if (controller.signal.aborted) return;
        sessionKey = credential;
        setMembership(value);
        setRows(records);
      } catch (err) {
        if (!controller.signal.aborted)
          setError(err instanceof Error ? err.message : "연결에 실패했습니다.");
      } finally {
        if (pending.current === controller && !controller.signal.aborted)
          setBusy(false);
      }
    },
    [path],
  );
  useEffect(() => {
    if (sessionKey) void connect(sessionKey);
  }, [connect]);

  function disconnect() {
    pending.current?.abort();
    stopSpeech();
    sessionKey = "";
    previousAttempt.current = null;
    setKey("");
    setDraft("");
    setRows([]);
    setMembership(null);
    setError("");
    setBusy(false);
  }

  async function submit(event: FormEvent) {
    event.preventDefault();
    const text = draft.trim();
    if (!text || busy) return;
    stopSpeech();
    const old = previousAttempt.current;
    const attempt =
      old?.text === text && old.style === style
        ? old
        : { text, style, id: crypto.randomUUID() };
    previousAttempt.current = attempt;
    const controller = new AbortController();
    pending.current = controller;
    setBusy(true);
    setError("");
    try {
      const result: Exchange = await (
        await request(sessionKey, path, controller.signal, {
          text,
          style,
          request_id: attempt.id,
        })
      ).json();
      if (controller.signal.aborted) return;
      setRows((items) => [
        ...items.filter((item) => item.request_id !== result.request_id),
        result,
      ]);
      setDraft("");
      previousAttempt.current = null;
    } catch (err) {
      if (!controller.signal.aborted)
        setError(
          err instanceof Error ? err.message : "대화를 전송하지 못했습니다.",
        );
    } finally {
      if (!controller.signal.aborted) setBusy(false);
    }
  }

  async function speak(row: Exchange) {
    stopSpeech();
    const controller = new AbortController();
    const current = () => !controller.signal.aborted;
    const player = new Player((level, brightness) => {
      if (current()) callbacks.current.onSpeechLevel?.(level, brightness);
    });
    playback.current = { controller, player };
    callbacks.current.onSpeechStart?.();
    setSpeaking(true);
    setError("");
    try {
      await player.unlock();
      const wav = await request(
        sessionKey,
        path + "/" + row.request_id + "/speech",
        controller.signal,
      );
      await player.play(await wav.arrayBuffer(), current);
    } catch (err) {
      if (current())
        setError(
          err instanceof Error ? err.message : "음성을 재생할 수 없습니다.",
        );
    } finally {
      if (current()) stopSpeech();
    }
  }

  return (
    <details
      className="subscriber-panel"
      open={expanded}
      onToggle={(e) => {
        panelWasOpen = e.currentTarget.open;
        setExpanded(panelWasOpen);
        if (!e.currentTarget.open) stopSpeech();
      }}
    >
      <summary>월 이용권 · 확장 대화</summary>
      {!membership ? (
        <form
          onSubmit={(e) => {
            e.preventDefault();
            void connect(key.trim());
          }}
        >
          <label>
            구매자 이용권 키{" "}
            <input
              type="password"
              autoComplete="off"
              required
              maxLength={64}
              value={key}
              onChange={(e) => setKey(e.target.value)}
            />
          </label>
          <button disabled={busy}>이용권 연결</button>
        </form>
      ) : (
        <>
          <p>
            {membership.active
              ? "이용 기한 " +
                new Date(membership.expires).toLocaleString("ko-KR")
              : "월 이용 기간이 끝났습니다. 무료 데모를 계속 사용할 수 있어요."}
          </p>
          <button type="button" onClick={disconnect}>
            이용권 연결 해제
          </button>
          {membership.active && (
            <>
              <div role="log" aria-label="구매자 대화 기록">
                {rows.map((row) => (
                  <article key={row.request_id}>
                    <p>{row.question}</p>
                    <p>{row.answer}</p>
                    {membership.speech_available && (
                      <button type="button" onClick={() => void speak(row)}>
                        {styleLabels[row.style]} 듣기
                      </button>
                    )}
                  </article>
                ))}
              </div>
              {speaking && (
                <button type="button" onClick={stopSpeech}>
                  구독 음성 중지
                </button>
              )}
              {membership.dialogue_available ? (
                <form onSubmit={submit}>
                  {membership.service === "claude" && (
                    <p>
                      보낸 메시지와 최근 대화 기록이 Claude Code를 통해
                      Anthropic으로 전송됩니다.
                    </p>
                  )}
                  {membership.service === "cloud" && (
                    <p>
                      보낸 메시지와 최근 대화가 연결된 클라우드 AI에서
                      처리됩니다.
                    </p>
                  )}
                  <label>
                    대화 스타일{" "}
                    <select
                      value={style}
                      onChange={(e) => setStyle(e.target.value as Style)}
                    >
                      <option value="calm">차분하게</option>
                      <option value="bright">경쾌하게</option>
                    </select>
                  </label>
                  <label>
                    구독 대화{" "}
                    <input
                      value={draft}
                      onChange={(e) => setDraft(e.target.value)}
                      maxLength={2000}
                      required
                      disabled={busy}
                    />
                  </label>
                  <button disabled={busy || !draft.trim()}>
                    {busy ? "답변 중" : "보내기"}
                  </button>
                </form>
              ) : (
                <p>운영자가 대화 모델을 연결하면 대화를 시작할 수 있습니다.</p>
              )}
              {!membership.speech_available && (
                <p>
                  음성 재생은 서버에 한국어 음성 워커를 연결하면 사용할 수
                  있습니다.
                </p>
              )}
            </>
          )}
        </>
      )}
      {error && <p role="alert">{error}</p>}
    </details>
  );
}
