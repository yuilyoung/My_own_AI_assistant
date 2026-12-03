import {
  lazy,
  Suspense,
  useLayoutEffect,
  useReducer,
  useRef,
  useState,
} from "react";
import { avatarNames, type AvatarCharacter } from "./avatar-cast";
import {
  StudioMotionControls,
  type StudioCue as Cue,
} from "./StudioMotionControls";
import { MotionAvatar } from "./MotionAvatar";
import { useNarrationPreview, type SpeechSample } from "./useNarrationPreview";
import { StudioCastGallery } from "./StudioCastGallery";

import type { Cast3DId } from "./CastModel3D";
import { castMedia } from "./cast-video";
import { cast3DProfiles } from "./cast3d-profiles";
import "./CastStudio3D.css";

const CastStudio3D = lazy(() => import("./CastStudio3D"));

type DemoStudioProps = {
  model3D?: Cast3DId | null;
  onModel3DChange?: (id: Cast3DId | null) => void;
  character: AvatarCharacter;
  onCharacterChange: (character: AvatarCharacter) => void;
};

const samples = {
  greeting: {
    label: "인사말 듣기",
    prompt: "안녕하세요!",
    cue: { emotion: "happy", gesture: "bow" },
  },
  intro: {
    label: "자기소개 듣기",
    prompt: "자기소개해 줄래요?",
    cue: { emotion: "thoughtful", gesture: "nod" },
  },
} as const satisfies Record<
  SpeechSample,
  { label: string; prompt: string; cue: Cue }
>;
const sampleOrder = ["greeting", "intro"] as const;

const replies: Record<AvatarCharacter, Record<SpeechSample, string>> = {
  hana: {
    greeting:
      "안녕하세요. 하나예요. 마침 학교 끝나고 쉬려던 참이에요. 오늘 하루 어땠어요? 저랑 잠깐 얘기해요.",
    intro:
      "저는 고등학생 하나예요. 추리 소설 진짜 좋아해요. 책을 읽다가 단서가 나오면 누가 범인일까 생각하는 게 제일 재밌어요.",
  },
  isol: {
    greeting:
      "안녕하세요! 저는 이솔이라고 해요. 오늘 수업이 일찍 끝났어요. 저기 나무 그늘에서 잠깐 같이 쉴래요?",
    intro:
      "이솔이라고 해요! 이번에 대학에 들어왔어요. 수업 사이에 예쁜 풍경이 보이면 작은 노트에 그려요.",
  },
  seorin: {
    greeting:
      "안녕하세요. 서린입니다. 만나서 반가워요. 오늘 가장 먼저 하고 싶은 일부터 들려주시겠어요?",
    intro:
      "저는 서린입니다. 회사에서는 프로젝트 일정을 맡고 있어요. 복잡한 일도 차근차근 정리하는 걸 좋아해요.",
  },
};

const idle = { emotion: "neutral", gesture: "idle" } as const;
const preparing = { emotion: "curious", gesture: "idle" } as const;

export function DemoStudio({
  character,
  onCharacterChange,
  model3D,
  onModel3DChange,
}: DemoStudioProps) {
  const [localModel, setLocalModel] = useState<Cast3DId | null>(() =>
    castMedia.seorin.film ? "seorin" : null,
  );
  const [castFormat, setCastFormat] = useState<"film" | "model">("film");
  const preview = useRef<HTMLElement>(null);
  const [focusRequest, focusPreview] = useReducer(
    (count: number) => count + 1,
    0,
  );
  const selected = model3D === undefined ? localModel : model3D;
  const previewLabel = selected
    ? `${cast3DProfiles[selected].name}의 ${castFormat === "film" && castMedia[selected].film ? "영상" : "3D"} 대화 미리보기`
    : `${avatarNames[character]}의 2D 대화 미리보기`;
  const chooseModel = (id: Cast3DId | null) => {
    if (selected !== id) setCastFormat("film");
    setLocalModel(id);
    onModel3DChange?.(id);
  };
  useLayoutEffect(() => {
    if (!focusRequest) return;
    preview.current?.focus({ preventScroll: true });
    preview.current?.scrollIntoView?.({ block: "start" });
  }, [focusRequest]);
  return (
    <section className="studio" id="demo" aria-label="캐릭터 데모">
      <StudioCastGallery
        character={character}
        model={selected}
        onSelect2D={(id) => {
          chooseModel(null);
          onCharacterChange(id);
          focusPreview();
        }}
        onSelect3D={(id) => {
          chooseModel(id);
          focusPreview();
        }}
      />
      <section
        className="studio-preview"
        id="studio-preview"
        aria-label={previewLabel}
        tabIndex={-1}
        ref={preview}
      >
        {selected ? (
          <Suspense fallback={<p role="status">캐릭터 불러오는 중…</p>}>
            <CastStudio3D
              key={selected}
              character={selected}
              format={castFormat}
              onFormatChange={setCastFormat}
            />
          </Suspense>
        ) : (
          <PaintedStudio key={character} character={character} />
        )}
      </section>
    </section>
  );
}

function PaintedStudio({ character }: { character: AvatarCharacter }) {
  const [sample, setSample] = useState<SpeechSample | null>(null);
  const [motion, setMotion] = useState<Cue | null>(null);
  const narration = useNarrationPreview(true, character);
  const { signal } = narration;
  const selected = sample ?? "greeting";
  const activeCue = signal
    ? signal.started
      ? samples[signal.sample].cue
      : preparing
    : motion;
  const { emotion, gesture } = activeCue ?? idle;
  const level = signal?.level ?? 0;

  return (
    <>
      <div className="studio-preview-header">
        <h2 id="studio-preview-title">대화 미리보기</h2>
        <div className="studio-samples" role="group" aria-label="대화 샘플">
          {sampleOrder.map((id) => (
            <button
              key={id}
              type="button"
              aria-pressed={id === selected}
              onClick={() => {
                setMotion(null);
                setSample(id);
                void narration.start(id);
              }}
            >
              {samples[id].label}
            </button>
          ))}
          {signal && (
            <button type="button" onClick={narration.stop}>
              재생 중지
            </button>
          )}
        </div>
      </div>
      {sample && narration.failed && (
        <p className="studio-error" role="alert">
          음성을 재생할 수 없습니다. 다시 시도해 주세요.
        </p>
      )}
      <div className="studio-preview-layout">
        <div className="studio-portrait">
          <div className="studio-stage">
            <MotionAvatar
              character={character}
              level={level}
              brightness={signal?.brightness}
              emotion={emotion}
              gesture={gesture}
              cue={activeCue ?? undefined}
            />
          </div>
          <div className="studio-stage-controls">
            <StudioMotionControls
              onMotion={(cue) => {
                narration.stop();
                setMotion(cue);
              }}
            />
            <div className="studio-voice">
              <p className="studio-playback-status" role="status">
                {signal
                  ? signal.started
                    ? "재생 중"
                    : "음성 준비 중"
                  : "재생 대기"}
              </p>
              <meter aria-label="음성 레벨" min="0" max="1" value={level} />
            </div>
          </div>
        </div>
        <div className="studio-thread" role="log" aria-label="샘플 대화">
          <article className="studio-message studio-message--user">
            <span className="studio-speaker">나</span>
            <p>{samples[selected].prompt}</p>
          </article>
          <article className="studio-message studio-message--avatar">
            <span className="studio-speaker">{avatarNames[character]}</span>
            <p>{replies[character][selected]}</p>
          </article>
        </div>
      </div>
    </>
  );
}
