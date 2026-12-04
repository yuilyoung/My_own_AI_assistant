import { useCallback, useState } from "react";
import { flushSync } from "react-dom";
import { LiveCastPortrait } from "./LiveCastPortrait";
import { CastVideoStage, type FilmShot } from "./CastVideoStage";
import { castMedia } from "./cast-video";
import {
  motionLabels,
  type ExpressionCue,
  type MotionCue,
} from "./avatar-motion";
import { CastModel3D, type Cast3DId } from "./CastModel3D";
import { cast3DProfiles } from "./cast3d-profiles";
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
    gesture: "bow",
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

export default function CastStudio3D({
  character,
  format,
  onFormatChange,
}: {
  character: Cast3DId;
  format: "film" | "model";
  onFormatChange: (format: "film" | "model") => void;
}) {
  const profile = cast3DProfiles[character];
  const availableFilm = castMedia[character].film;
  const film = format === "film" ? availableFilm : undefined;
  const [shot, setShot] = useState<FilmShot>();
  const [failedShot, setFailedShot] = useState<FilmShot>();
  const finishShot = useCallback(() => setShot(undefined), []);
  const failShot = useCallback((failed: FilmShot) => {
    setShot(undefined);
    setFailedShot(failed);
  }, []);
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
    setShot(undefined);
    setFailedShot(undefined);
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
    setShot(undefined);
    setFailedShot(undefined);
    setPlayRequest((value) => value + 1);
  }
  function play(kind: Cast3DSample) {
    stop();
    setSample(kind);
    if (film) {
      // Commit and start the native player within the click on iOS.
      flushSync(() =>
        setShot({
          url: film.samples[kind],
          spoken: true,
          label: clips[kind].label,
        }),
      );
    } else {
      void playClip(kind);
    }
  }

  return (
    <>
      <div className="studio-preview-header">
        <h2 id="studio-preview-title">{profile.name}의 대화 미리보기</h2>
        {availableFilm && (
          <label className="cast-format-select">
            미리보기 형식
            <select
              value={format}
              onChange={(event) => {
                stop();
                setReady(false);
                onFormatChange(
                  event.target.value === "model" ? "model" : "film",
                );
              }}
            >
              <option value="film">영상</option>
              <option value="model">3D 모델</option>
            </select>
          </label>
        )}
        <div className="studio-samples" role="group" aria-label="대화 샘플">
          {sampleOrder.map((id) => (
            <button
              key={id}
              type="button"
              aria-pressed={id === sample}
              onClick={() => play(id)}
            >
              {clips[id].label}
            </button>
          ))}
          {(signal || speech || shot) && (
            <button type="button" onClick={stop}>
              재생 중지
            </button>
          )}
        </div>
      </div>
      {failedShot && (
        <div className="studio-error" role="alert">
          영상을 재생할 수 없습니다.{" "}
          {failedShot.spoken && (
            <button
              type="button"
              onClick={() => {
                stop();
                void playClip(sample);
              }}
            >
              음성 샘플 듣기
            </button>
          )}
        </div>
      )}
      {failed && (
        <p className="studio-error" role="alert">
          음성을 재생할 수 없습니다. 다시 시도해 주세요.
        </p>
      )}
      <div className="studio-preview-layout">
        <div className="studio-portrait">
          <div className="studio-stage">
            {film ? (
              <CastVideoStage
                request={playRequest}
                film={film}
                name={profile.name}
                shot={shot}
                posterOnly={Boolean(signal)}
                onEnded={finishShot}
                onError={failShot}
              >
                {speech ? (
                  <LiveCastPortrait
                    actor={character}
                    name={profile.name}
                    level={speech.level}
                    brightness={speech.brightness}
                  />
                ) : undefined}
              </CastVideoStage>
            ) : (
              <CastModel3D
                character={character}
                level={level}
                lipShape={
                  signal?.started
                    ? sampleArticulation(
                        character,
                        signal.sample,
                        signal.elapsed,
                      )
                    : undefined
                }
                brightness={signal?.brightness ?? speech?.brightness}
                gesture={visibleCue?.gesture ?? (speech ? "nod" : "idle")}
                emotion={visibleCue?.emotion ?? (speech ? "happy" : "neutral")}
                cueToken={playRequest}
                onReadyChange={setReady}
              />
            )}
          </div>
          <div className="studio-stage-controls">
            <StudioMotionControls
              available={film?.motions}
              disabled={!film && !ready}
              onMotion={(cue) => {
                stop();
                const url = film?.motions[cue.gesture];
                if (url)
                  flushSync(() =>
                    setShot({
                      url,
                      spoken: false,
                      label: motionLabels[cue.gesture],
                    }),
                  );
                else setMotion(cue);
              }}
            />
            <div className="studio-voice">
              <span role="status">
                {shot
                  ? shot.spoken
                    ? "대화 영상 재생 중"
                    : "동작 영상 재생 중"
                  : signal || speech
                    ? "음성 재생 중"
                    : "재생 대기"}
              </span>
              {(!film || signal || speech) && (
                <meter aria-label="음성 레벨" min="0" max="1" value={level} />
              )}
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
