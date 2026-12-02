import { useCallback, useRef, useState } from "react";
import type { ExpressionCue, MotionCue } from "./avatar-motion";
import { CastModel3D, type Cast3DId } from "./CastModel3D";
import { cast3DIds, cast3DProfiles } from "./cast3d-profiles";
import { cast3dAudio, type Cast3DSample } from "./cast3d-audio";
import { useBundledNarration } from "./useNarrationPreview";
import { StudioMotionControls, type StudioCue } from "./StudioMotionControls";
import { SubscriberPanel } from "./SubscriberPanel";

import { sampleArticulation } from "./korean-lips";

const clips = {
  greeting: {
    label: "인사말 듣기",
    prompt: "안녕하세요!",
    emotion: "happy",
    gesture: "greeting",
  },
  intro: {
    label: "자기소개 듣기",
    prompt: "자기소개해 줄래요?",
    emotion: "thoughtful",
    gesture: "nod",
  },
  dialogue: {
    label: "대화 샘플 듣기",
    prompt: "우리 무슨 이야기 할까요?",
    emotion: "curious",
    gesture: "tilt",
  },
} as const satisfies Record<
  Cast3DSample,
  { label: string; prompt: string; emotion: ExpressionCue; gesture: MotionCue }
>;
const sampleOrder: Cast3DSample[] = ["greeting", "intro", "dialogue"];

const portraits = import.meta.glob<string>("./models3d/*.webp", {
  eager: true,
  query: "?url",
  import: "default",
});

type ModelChoice = { character: Cast3DId; onSelect: (id: Cast3DId) => void };

export default function CastStudio3D({ character, onSelect }: ModelChoice) {
  const stage = useRef<HTMLElement>(null);
  const select = (id: Cast3DId) => {
    onSelect(id);
    stage.current?.focus({ preventScroll: true });
    stage.current?.scrollIntoView?.({ block: "start" });
  };
  return (
    <>
      <div
        className="studio-cast cast-grid-3d"
        role="group"
        aria-label="3D 캐릭터 선택"
      >
        {cast3DIds.map((id) => {
          const { name, role, quote } = cast3DProfiles[id];
          return (
            <button
              key={id}
              type="button"
              className="studio-cast-option"
              data-character={id}
              aria-label={`${name} ${role}`}
              aria-describedby={`cast3d-quote-${id}`}
              aria-controls="studio-preview"
              aria-pressed={id === character}
              onClick={() => select(id)}
            >
              <span className="studio-cast-media">
                <img
                  src={portraits[`./models3d/${id}.webp`]}
                  alt=""
                  width="640"
                  height="512"
                />
                <span className="studio-cast-name">{name}</span>
                {id === character && (
                  <span className="studio-cast-selected" aria-hidden="true">
                    ✓
                  </span>
                )}
              </span>
              <span className="studio-cast-details">
                <span className="studio-cast-role">{role}</span>
                <span className="studio-cast-quote" id={`cast3d-quote-${id}`}>
                  “{quote}”
                </span>
              </span>
            </button>
          );
        })}
      </div>
      <section
        className="studio-preview"
        id="studio-preview"
        ref={stage}
        aria-labelledby="studio-preview-title"
        tabIndex={-1}
      >
        <CastPreview key={character} character={character} />
      </section>
    </>
  );
}

function CastPreview({ character }: { character: Cast3DId }) {
  const profile = cast3DProfiles[character];
  const audio = cast3dAudio[character];
  const [sample, setSample] = useState<Cast3DSample>("greeting");
  const [motion, setMotion] = useState<StudioCue | null>(null);
  const [ready, setReady] = useState(false);
  const [mode, setMode] = useState<"assistant" | "companion">("assistant");
  const [playRequest, setPlayRequest] = useState(0);
  const [speech, setSpeech] = useState<{
    level: number;
    brightness: number;
  } | null>(null);
  const {
    signal,
    failed,
    start: playClip,
    stop: stopClip,
  } = useBundledNarration(audio);
  const level = signal?.level ?? speech?.level ?? 0;
  const visibleCue = signal?.started ? clips[signal.sample] : motion;

  const startSpeech = useCallback(() => {
    stopClip();
    setMotion(null);
    setSpeech({ level: 0, brightness: 0.5 });
  }, [stopClip]);
  const updateSpeech = useCallback(
    (level: number, brightness = 0.5) => setSpeech({ level, brightness }),
    [],
  );
  const endSpeech = useCallback(() => setSpeech(null), []);
  function stop() {
    stopClip();
    setMotion(null);
    setSpeech(null);
    setPlayRequest((value) => value + 1);
  }
  function play(kind: Cast3DSample) {
    stop();
    setSample(kind);
    void playClip(kind);
  }

  return (
    <>
      <div className="studio-preview-header">
        <h2 id="studio-preview-title">{profile.name}의 대화 미리보기</h2>
        <div className="studio-samples" role="group" aria-label="대화 샘플">
          {sampleOrder.map((id) => (
            <button
              key={id}
              type="button"
              aria-pressed={id === sample}
              disabled={!ready}
              onClick={() => play(id)}
            >
              {clips[id].label}
            </button>
          ))}
          {(signal || speech) && (
            <button type="button" onClick={stop}>
              재생 중지
            </button>
          )}
        </div>
      </div>
      {failed && (
        <p className="studio-error" role="alert">
          음성을 재생할 수 없습니다. 다시 시도해 주세요.
        </p>
      )}
      <div className="studio-preview-layout">
        <div className="studio-portrait">
          <div className="studio-stage">
            <CastModel3D
              character={character}
              level={level}
              lipShape={
                signal?.started
                  ? sampleArticulation(character, signal.sample, signal.elapsed)
                  : undefined
              }
              brightness={signal?.brightness ?? speech?.brightness}
              gesture={visibleCue?.gesture ?? (speech ? "nod" : "idle")}
              emotion={visibleCue?.emotion ?? (speech ? "happy" : "neutral")}
              cueToken={playRequest}
              onReadyChange={setReady}
            />
          </div>
          <div className="studio-stage-controls">
            <StudioMotionControls
              disabled={!ready}
              onMotion={(cue) => {
                stop();
                setMotion(cue);
              }}
            />
            <div className="studio-voice">
              <span role="status">
                {signal || speech ? "음성 재생 중" : "재생 대기"}
              </span>
              <meter aria-label="음성 레벨" min="0" max="1" value={level} />
            </div>
          </div>
        </div>
        <div className="studio-thread" role="log" aria-label="샘플 대화">
          <article className="studio-message studio-message--user">
            <span className="studio-speaker">나</span>
            <p>{clips[sample].prompt}</p>
          </article>
          <article className="studio-message studio-message--avatar">
            <span className="studio-speaker">{profile.name}</span>
            <p>{audio[sample].text}</p>
          </article>
        </div>
      </div>
      <div className="cast-member-preview">
        {profile.adult && (
          <label className="cast-mode-select">
            대화 모드
            <select
              value={mode}
              onChange={(event) => {
                stop();
                setMode(
                  event.target.value === "companion"
                    ? "companion"
                    : "assistant",
                );
              }}
            >
              <option value="assistant">일반 대화</option>
              <option value="companion">가상 소개팅</option>
            </select>
          </label>
        )}
        <SubscriberPanel
          key={mode}
          character={character}
          mode={mode}
          stopToken={playRequest}
          onSpeechStart={startSpeech}
          onSpeechLevel={updateSpeech}
          onSpeechEnd={endSpeech}
        />
      </div>
    </>
  );
}
