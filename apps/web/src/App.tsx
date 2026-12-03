import { useEffect, useRef, useState, useSyncExternalStore } from "react";
import type { FormEvent } from "react";
import { GatewayClient, type ServiceId } from "./gateway";
import { AvatarPanel } from "./AvatarPanel";
import { DesktopPet, isPetWindow } from "./DesktopPet";
import { DemoStudio } from "./DemoStudio";
import { characterForMode, type AvatarCharacter } from "./avatar-cast";
import {
  AvatarMotionBridge,
  isExpressionCue,
  isMotionCue,
} from "./avatar-motion";
import { LiveCastPortrait } from "./LiveCastPortrait";
import { CastVideoStage } from "./CastVideoStage";
import { castMedia } from "./cast-video";
import { CastModel3D, type Cast3DId } from "./CastModel3D";
import { cast3DIds, cast3DProfiles } from "./cast3d-profiles";
import { dispatchAvatarCues } from "./avatar-cues";
import { Conversation } from "./conversation";
import { Player } from "../../diagnostics/player.mjs";
import { MicrophoneRecorder } from "../../diagnostics/recorder.mjs";
import "./site.css";

const serviceLabels: Record<ServiceId, string> = {
  demo: "DEMO",
  local: "LOCAL",
  cloud: "CLOUD",
  claude: "CLAUDE",
};

function Workspace({
  app,
  character,
  onCharacterChange,
  model3D,
  onModel3DChange,
  level,
  brightness,
  bridge,
}: {
  app: Conversation;
  character: AvatarCharacter;
  onCharacterChange: (character: AvatarCharacter) => void;
  model3D: Cast3DId | null;
  onModel3DChange: (id: Cast3DId | null) => void;
  level: number;
  brightness: number;
  bridge: AvatarMotionBridge;
}) {
  const state = useSyncExternalStore(app.subscribe, app.snapshot);
  const [datingModel, setDatingModel] = useState<Cast3DId | null>();
  const [memory, setMemory] = useState(""),
    [note, setNote] = useState("");
  const end = useRef<HTMLDivElement>(null);
  useEffect(() => {
    end.current?.scrollIntoView?.({ block: "nearest" });
  }, [state.messages]);
  useEffect(() => {
    const leave = () => app.stop();
    addEventListener("pagehide", leave);
    return () => removeEventListener("pagehide", leave);
  }, [app]);
  const save = async (e: FormEvent, kind: "memories" | "notes") => {
    e.preventDefault();
    const value = kind === "memories" ? memory : note;
    if (
      (await app.save(kind, value)) &&
      app.snapshot().session === state.session
    ) {
      const setDraft = kind === "memories" ? setMemory : setNote;
      setDraft((current) => (current === value ? "" : current));
    }
  };
  if (!state.status)
    return (
      <section className="pairing">
        <h2>비서 서버 연결</h2>
        {state.busy ? (
          <p role="status">서버 연결을 확인하고 있습니다.</p>
        ) : (
          <>
            {state.error && (
              <p role="alert" className="error">
                {state.error}
              </p>
            )}
            <button className="primary" onClick={() => void app.connect()}>
              다시 연결
            </button>
          </>
        )}
      </section>
    );
  const selectedService = state.status?.services?.find(
    (item) => item.id === state.service,
  );
  const serviceLabel = serviceLabels[state.service ?? "demo"];
  const model = selectedService?.model ?? state.status?.model;
  const mode = state.mode === "assistant" ? "개인 비서" : "가상 소개팅";
  const firstDatingModel =
    model3D && cast3DProfiles[model3D].adult ? model3D : "seorin";
  const activeModel =
    state.mode === "companion"
      ? datingModel === undefined
        ? firstDatingModel
        : datingModel
      : model3D;
  const film = activeModel ? castMedia[activeModel].film : undefined;
  const cue = state.latestCue;
  const voiceLabel = {
    idle: "마이크로 입력",
    opening: "마이크 권한 확인 중",
    recording: "녹음 완료",
    transcribing: "음성 인식 중",
  }[state.voice];
  return (
    <>
      <section className="service-settings" aria-label="서비스 연결 설정">
        <label htmlFor="llm-service">LLM 서비스</label>
        <select
          id="llm-service"
          value={state.service ?? "demo"}
          disabled={!state.status}
          onChange={(event) => {
            setMemory("");
            setNote("");
            void app.changeService(event.target.value as ServiceId);
          }}
        >
          {(
            state.status?.services ?? [
              {
                id: state.service ?? "demo",
                label:
                  state.service === "claude" ? "Claude 구독" : serviceLabel,
                available: true,
                model,
              },
            ]
          ).map((option) => (
            <option
              key={option.id}
              value={option.id}
              disabled={!option.available}
            >
              {option.label}
              {option.available ? "" : " · 설정 필요"}
            </option>
          ))}
        </select>
        <p className="hint">
          서비스를 바꾸면 진행 중인 응답을 중지하고 새 대화를 시작합니다. 기억과
          메모는 서비스별로 분리됩니다.
        </p>
        {state.service === "cloud" && (
          <p className="notice">
            이 서비스의 메시지와 저장한 기억은 설정한 클라우드 제공자에게
            전송됩니다.
          </p>
        )}
        {state.service === "claude" && (
          <p className="notice">
            이 PC에서 인증된 Claude Code를 사용합니다. 메시지와 저장한 기억은
            Anthropic으로 전송됩니다.
          </p>
        )}
        {state.service === "local" && (
          <p className="hint">
            로컬 모델은 이 웹사이트를 실행하는 서버의 Ollama를 사용합니다. 다른
            PC의 Ollama에는 자동 연결되지 않습니다.
          </p>
        )}
        {state.status?.services
          ?.filter((item) => !item.available && item.reason !== state.error)
          .map((item) => (
            <p className="hint" key={item.id}>
              {item.label}: {item.reason || "서버 연결 설정이 필요합니다."}
            </p>
          ))}
        {state.status.services?.some((item) => !item.available) &&
          (state.session || selectedService?.available === false) && (
            <button
              type="button"
              disabled={state.busy || state.voice !== "idle"}
              onClick={() => void app.retryConnection()}
            >
              서비스 설정 다시 확인
            </button>
          )}
      </section>
      <nav aria-label="대화 모드">
        {(["assistant", "companion"] as const).map((value) => (
          <button
            key={value}
            aria-pressed={state.mode === value}
            onClick={() => {
              setMemory("");
              setNote("");
              void app.changeMode(value);
            }}
          >
            {value === "assistant" ? "개인 비서" : "가상 소개팅"}
          </button>
        ))}
      </nav>
      <div className="workspace">
        <aside className="avatar-container">
          <label className="avatar-panel__label">
            캐릭터 표현
            <select
              className="avatar-panel__select"
              aria-label="캐릭터 표현"
              value={activeModel ?? ""}
              disabled={!state.session}
              onChange={(event) => {
                app.stop();
                const selected = (event.target.value ||
                  null) as Cast3DId | null;
                if (state.mode === "companion") setDatingModel(selected);
                else onModel3DChange(selected);
              }}
            >
              <option value="">2D 아바타</option>
              {cast3DIds
                .filter(
                  (id) =>
                    state.mode === "assistant" || cast3DProfiles[id].adult,
                )
                .map((id) => (
                  <option key={id} value={id}>
                    {castMedia[id].film ? "영상" : "3D"} ·{" "}
                    {cast3DProfiles[id].name} · {cast3DProfiles[id].role}
                  </option>
                ))}
            </select>
          </label>
          {activeModel && film ? (
            <CastVideoStage
              key={`${state.mode}/${activeModel}`}
              film={film}
              name={cast3DProfiles[activeModel].name}
            >
              {state.speaking ? (
                <LiveCastPortrait
                  actor={activeModel}
                  gesture={isMotionCue(cue?.gesture) ? cue.gesture : undefined}
                  name={cast3DProfiles[activeModel].name}
                  level={level}
                  brightness={brightness}
                />
              ) : undefined}
            </CastVideoStage>
          ) : activeModel ? (
            <CastModel3D
              character={activeModel}
              level={level}
              brightness={brightness}
              gesture={isMotionCue(cue?.gesture) ? cue.gesture : "idle"}
              emotion={isExpressionCue(cue?.emotion) ? cue.emotion : "neutral"}
              cueToken={cue}
            />
          ) : (
            <AvatarPanel
              key={`${state.mode}:${state.service}`}
              bridge={bridge}
              mode={state.mode}
              defaultCharacter={character}
              onCharacterChange={onCharacterChange}
              level={level}
              brightness={brightness}
              cue={state.latestCue ?? undefined}
              busy={state.busy}
              voiceActive={state.voice !== "idle"}
            />
          )}
        </aside>
        <section className="chat-panel">
          <div className="chat-heading">
            <h2>{mode}</h2>
            <span role="status">
              {state.voice !== "idle"
                ? voiceLabel
                : state.busy
                  ? state.session
                    ? "응답 준비 중"
                    : "대화 연결 중"
                  : state.session
                    ? "대화 준비됨"
                    : "대화 연결 대기"}
            </span>
          </div>
          {state.status && (
            <p className="notice">
              {state.service === "demo"
                ? "DEMO · 고정 응답입니다. 실제 AI 생성 답변이 아닙니다."
                : [serviceLabel, model].filter(Boolean).join(" · ")}{" "}
              / TTS: {state.status.tts} / STT:{" "}
              {state.status.stt_enabled ? "연결됨" : "미연결"}
            </p>
          )}
          <section
            role="log"
            aria-label="대화 내용"
            aria-live="polite"
            className="messages"
          >
            {state.messages.length === 0 ? (
              <p className="empty">
                {mode}와 대화를 시작하세요. 기억은 모드별로 분리됩니다.
              </p>
            ) : (
              state.messages.map((message, i) => (
                <article key={i} className={"bubble " + message.role}>
                  <small>{message.role === "user" ? "나" : mode}</small>
                  <p>{message.text}</p>
                </article>
              ))
            )}
            <div ref={end} />
          </section>
          <form
            onSubmit={(e) => {
              e.preventDefault();
              void app.send(
                activeModel ?? characterForMode(character, state.mode),
              );
            }}
          >
            <label htmlFor="message">메시지</label>
            <textarea
              id="message"
              maxLength={2000}
              value={state.input}
              disabled={!state.session || state.busy || state.voice !== "idle"}
              onChange={(e) => app.setInput(e.target.value)}
              placeholder="내용을 입력하거나 마이크로 입력하세요"
            />
            <p className="hint">
              음성 인식 결과는 입력창에서 확인·수정한 뒤 전송합니다. 녹음은 최대
              30초입니다.
            </p>
            <div className="actions">
              <button
                type="button"
                onClick={() => void app.toggleMicrophone()}
                disabled={
                  !state.session ||
                  !state.status?.stt_enabled ||
                  state.busy ||
                  ["opening", "transcribing"].includes(state.voice)
                }
              >
                {voiceLabel}
              </button>
              <button
                type="button"
                disabled={!state.busy && state.voice === "idle"}
                onClick={() => app.stop()}
              >
                중지
              </button>
              <button
                className="primary"
                disabled={
                  !state.session ||
                  state.busy ||
                  state.voice !== "idle" ||
                  !state.input.trim()
                }
              >
                전송
              </button>
            </div>
          </form>
          {state.error && (
            <p role="alert" className="error">
              {state.error}
            </p>
          )}
          {!state.session &&
            !state.busy &&
            selectedService?.available !== false && (
              <button onClick={() => void app.retryConnection()}>
                대화 연결 다시 시도
              </button>
            )}
          {state.warning && (
            <p role="status" className="notice">
              {state.warning}
            </p>
          )}
        </section>
      </div>
      <section className="storage" aria-label="기억과 메모">
        {Object.entries(state.storageErrors).map(([operation, message]) =>
          message ? (
            <p key={operation} role="alert" className="error">
              {message}{" "}
              {operation === "list" && (
                <button type="button" onClick={() => void app.refresh()}>
                  저장 목록 다시 불러오기
                </button>
              )}
            </p>
          ) : null,
        )}
        <div>
          <h2>승인한 기억</h2>
          <p>직접 저장한 내용만 이 모드의 다음 대화에 반영합니다.</p>
          <form onSubmit={(e) => void save(e, "memories")}>
            <label htmlFor="memory">기억할 내용</label>
            <input
              id="memory"
              maxLength={500}
              value={memory}
              onChange={(e) => setMemory(e.target.value)}
              required
            />
            <button disabled={!state.session}>기억 저장</button>
          </form>
          <ul>
            {state.memories.map((item) => (
              <li key={item.id}>
                {item.text}
                <button
                  onClick={() => void app.forget(item.id)}
                  aria-label={"기억 삭제: " + item.text}
                >
                  삭제
                </button>
              </li>
            ))}
          </ul>
        </div>
        {state.mode === "assistant" && (
          <div>
            <h2>비서 메모</h2>
            <form onSubmit={(e) => void save(e, "notes")}>
              <label htmlFor="note">비서 메모</label>
              <input
                id="note"
                maxLength={500}
                value={note}
                onChange={(e) => setNote(e.target.value)}
                required
              />
              <button disabled={!state.session}>메모 저장</button>
            </form>
            <ul>
              {state.notes.map((item) => (
                <li key={item.id}>{item.text}</li>
              ))}
            </ul>
          </div>
        )}
      </section>
    </>
  );
}
export function App() {
  return isPetWindow(location) ? <DesktopPet /> : <WebApp />;
}

function WebApp() {
  const [token, setToken] = useState("");
  // The landing preview can feature a film before the visitor chooses a workspace avatar.
  const [model3D, setModel3D] = useState<Cast3DId | null>();
  const [character, setCharacter] = useState<AvatarCharacter>("seorin");
  const [app, setApp] = useState<Conversation | null>(null),
    [level, setLevel] = useState(0),
    [brightness, setBrightness] = useState(0.5);
  const avatarBridge = useRef<AvatarMotionBridge | null>(null);
  useEffect(() => {
    const readFragment = () => {
      if (!location.hash) return;
      const fragment = new URLSearchParams(location.hash.slice(1));
      if (!fragment.has("token")) return;
      const incoming = fragment.get("token");
      history.replaceState(
        history.state,
        "",
        location.pathname + location.search,
      );
      if (incoming && !app?.snapshot().status) {
        app?.stop();
        setApp(null);
        setToken(incoming);
      }
    };
    readFragment();
    window.addEventListener("hashchange", readFragment);
    return () => window.removeEventListener("hashchange", readFragment);
  }, [app]);
  useEffect(
    () => () => {
      app?.dispose();
      avatarBridge.current?.detach();
    },
    [app],
  );
  const connect = (e: FormEvent) => {
    e.preventDefault();
    if (!token.trim()) return;
    const bridge = (avatarBridge.current ??= new AvatarMotionBridge());
    const next = new Conversation(
      new GatewayClient(token.trim()),
      new Player((value, voiceBrightness = 0.5) => {
        setLevel(value);
        setBrightness(Math.round(voiceBrightness * 32) / 32);
        bridge.onAudioLevel(value);
      }),
      new MicrophoneRecorder(),
      250,
      (segment) => dispatchAvatarCues(bridge, segment),
    );
    setApp(next);
    setToken("");
    void next.connect();
  };
  if (app && avatarBridge.current) {
    return (
      <main className="site-workspace">
        <header>
          <p className="eyebrow">MY COMPANION</p>
          <h1>My own AI assistant</h1>
          <p>나를 돕는 비서, 이야기를 나누는 친구</p>
        </header>
        <Workspace
          app={app}
          character={character}
          model3D={model3D ?? null}
          onModel3DChange={setModel3D}
          onCharacterChange={setCharacter}
          level={level}
          brightness={brightness}
          bridge={avatarBridge.current}
        />
        <button
          className="disconnect"
          onClick={() => {
            app.dispose();
            setApp(null);
          }}
        >
          연결 해제 / 토큰 다시 입력
        </button>
        <footer>
          대화는 연결한 서버에 저장됩니다. 로컬 실행은 해당 PC, 클라우드 실행은
          배포 서버의 저장소를 사용합니다. 소개팅 모드에는 비서 도구가 제공되지
          않습니다.
        </footer>
      </main>
    );
  }

  return (
    <main id="top" className="site-shell">
      <header className="site-header">
        <a className="site-brand" href="#top">
          <span className="site-mark" aria-hidden="true">
            <i />
            <i />
            <i />
          </span>
          <span>My Companion</span>
        </a>
        <nav className="site-nav" aria-label="둘러보기">
          <a href="#characters">캐릭터 데모</a>
          <a href="#connection">연결 안내</a>
        </nav>
        <a className="site-header-action" href="#connection">
          내 AI 연결 <span aria-hidden="true">↗</span>
        </a>
      </header>
      <section className="site-hero" aria-labelledby="demo-title">
        <h1 id="demo-title">캐릭터와 대화</h1>
        <p>
          카드를 골라 샘플 대화를 듣고 캐릭터의 움직임을 확인해 보세요.
          <span>토큰 없이 체험할 수 있어요.</span>
        </p>
      </section>
      <DemoStudio
        character={character}
        onCharacterChange={setCharacter}
        model3D={model3D}
        onModel3DChange={setModel3D}
      />
      <section
        id="connection"
        className="site-connection"
        aria-labelledby="connection-title"
      >
        <div className="site-connection-info">
          <h2 id="connection-title">내 AI 연결</h2>
          <p>
            연결 토큰은 이 앱 서버의 대화 기록, 저장한 기억, AI 요청을 보호하는
            접근 키입니다.
          </p>
          <div className="site-connection-modes">
            <div>
              <h3>Windows · Claude 구독</h3>
              <p>
                Windows 설치본에서 공식 Claude Code에 본인 구독 계정으로
                로그인하면 이 PC에서 대화할 수 있습니다. 바탕화면 펫으로 쓰려면
                Pet.cmd를 실행하세요.
              </p>
            </div>
            <div>
              <h3>공개 사이트 · 서버 API</h3>
              <p>
                공개 사이트의 실제 대화에는 운영자가 서버에 설정한 OpenAI 호환
                API가 필요합니다. Claude 구독은 Windows 로컬 연결에서
                사용합니다.
              </p>
            </div>
          </div>
        </div>
        <form className="pairing site-pairing" onSubmit={connect}>
          <h3>비서 서버 연결</h3>
          <p id="site-token-help">
            Windows 실행 창에 나온 연결 주소를 열면 토큰이 자동으로 입력됩니다.
            공개 사이트의 토큰은 운영자에게 받으세요.
          </p>
          <label htmlFor="token">연결 토큰</label>
          <input
            id="token"
            type="password"
            autoComplete="off"
            aria-describedby="site-token-help"
            value={token}
            onChange={(e) => setToken(e.target.value)}
            required
          />
          <button className="primary">연결</button>
        </form>
      </section>
    </main>
  );
}
