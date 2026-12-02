import { useEffect, useRef, useState } from "react";
import type { NarrationInput } from "./narration-motion";
import type { CastStage } from "./CastModel3DStage";
import "./CastModel3D.css";

const castNames = {
  hana: "하나",
  isol: "이솔",
  seorin: "서린",
  doyun: "도윤",
  jihu: "지후",
  hyeonu: "현우",
} as const;

const scenery = import.meta.glob<string>("./scenes3d/*.webp", {
  eager: true,
  query: "?url",
  import: "default",
});

const fullBodyScenery = import.meta.glob<string>("./fullbody-scenes/*.webp", {
  eager: true,
  query: "?url",
  import: "default",
});

export type Cast3DId = keyof typeof castNames;

type Props = Partial<Omit<NarrationInput, "focus" | "armReady">> & {
  character: Cast3DId;
  className?: string;
  onReadyChange?: (ready: boolean) => void;
};

export function CastModel3D({
  character,
  className,
  onReadyChange,
  gesture = "idle",
  emotion = "neutral",
  level = 0,
  lipShape,
  brightness = 0.5,
  cueToken,
}: Props) {
  const canvas = useRef<HTMLCanvasElement>(null);
  const [stage, setStage] = useState<CastStage | null>(null);
  const [error, setError] = useState("");
  const [readyId, setReadyId] = useState<Cast3DId | null>(null);
  const [attempt, setAttempt] = useState(0);
  const [closeView, setCloseView] = useState(false);
  const ready = readyId === character && !error;

  useEffect(() => {
    const surface = canvas.current;
    if (!surface) return;
    let active = true;
    let instance: CastStage | undefined;
    setError("");
    const lost = (event: Event) => {
      event.preventDefault();
      setReadyId(null);
      setError("3D 화면 연결이 중단되었습니다.");
    };
    surface.addEventListener("webglcontextlost", lost);
    void import("./CastModel3DStage")
      .then(({ createCastStage }) => {
        if (!active) return;
        instance = createCastStage(surface);
        setStage(instance);
      })
      .catch(() => {
        if (active) setError("이 브라우저에서 3D 화면을 시작할 수 없습니다.");
      });
    return () => {
      active = false;
      surface.removeEventListener("webglcontextlost", lost);
      instance?.dispose();
    };
  }, [attempt]);

  useEffect(() => {
    if (!stage) return;
    const request = new AbortController();
    setReadyId(null);
    setCloseView(false);
    setError("");
    void stage.load(character, request.signal).then(
      () => {
        if (!request.signal.aborted) setReadyId(character);
      },
      () => {
        if (!request.signal.aborted) {
          setError("캐릭터 모델을 불러오지 못했습니다.");
        }
      },
    );
    return () => request.abort();
  }, [character, stage]);

  useEffect(() => {
    stage?.setInput({
      gesture,
      emotion,
      cueToken,
      level,
      brightness,
      lipShape,
    });
  }, [stage, gesture, emotion, cueToken, level, brightness, lipShape]);

  useEffect(() => {
    onReadyChange?.(ready);
  }, [onReadyChange, ready]);

  const fullBody = ready && stage?.hasFullBody();
  const room =
    (fullBody && fullBodyScenery["./fullbody-scenes/" + character + ".webp"]) ||
    scenery["./scenes3d/" + character + ".webp"];

  return (
    <div
      className={["cast-model-view", className].filter(Boolean).join(" ")}
      data-character={character}
    >
      <img
        className="cast-model-view__scenery"
        src={room}
        alt=""
        aria-hidden="true"
        decoding="async"
        draggable={false}
      />
      <canvas
        key={attempt}
        ref={canvas}
        role="img"
        tabIndex={0}
        aria-description="드래그하거나 좌우 방향키를 누르면 옆모습을 볼 수 있습니다. Home 키로 처음 각도로 돌아갑니다."
        aria-label={castNames[character] + " 3D 캐릭터"}
        data-character={character}
        data-ready={ready}
      />
      {fullBody && (
        <button
          type="button"
          className="cast-model-view__camera"
          aria-label={closeView ? "전신 보기" : "얼굴 가까이 보기"}
          onClick={() => {
            stage?.setCloseView(!closeView);
            setCloseView(!closeView);
          }}
        >
          {closeView ? "전신 보기" : "얼굴 가까이 보기"}
        </button>
      )}
      {!ready && (
        <div className="cast-model-view__status" role="status">
          {error || "3D 캐릭터를 불러오는 중"}
          {error && (
            <button
              type="button"
              onClick={() => {
                setStage(null);
                setReadyId(null);
                setAttempt((value) => value + 1);
              }}
            >
              다시 시도
            </button>
          )}
        </div>
      )}
    </div>
  );
}
