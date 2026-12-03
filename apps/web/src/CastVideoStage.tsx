import type { ReactNode } from "react";
import { useLayoutEffect, useRef, useState } from "react";
import { useReducedMotion } from "./useReducedMotion";
import type { CastFilm } from "./cast-video";

export type FilmShot = { url: string; spoken: boolean; label: string };
type Props = {
  film: CastFilm;
  name: string;
  shot?: FilmShot;
  posterOnly?: boolean;
  children?: ReactNode;
  request?: number;
  onEnded?: () => void;
  onError?: (shot: FilmShot) => void;
};

export function CastVideoStage({
  film,
  name,
  shot,
  posterOnly,
  children,
  request,
  onEnded,
  onError,
}: Props) {
  const reduced = useReducedMotion();
  const [pauseIdle, setPauseIdle] = useState(false);
  const [idleFailed, setIdleFailed] = useState(false);
  const ref = useRef<HTMLVideoElement>(null);
  const idle = !shot;
  const source =
    children || posterOnly || (idle && (pauseIdle || reduced || idleFailed))
      ? undefined
      : (shot?.url ?? film.idle);
  const hideMotion = Boolean(shot?.spoken && reduced);
  useLayoutEffect(() => {
    const video = ref.current;
    if (!video || !source) return;
    let active = true;
    const failed = () => {
      if (!active) return;
      active = false;
      if (shot) onError?.(shot);
      else setIdleFailed(true);
    };
    const stopOnLeave = () => video.pause();
    video.addEventListener("error", failed);
    const ended = () => {
      if (active && !idle) onEnded?.();
    };
    video.addEventListener("ended", ended);
    window.addEventListener("pagehide", stopOnLeave);
    video.src = source;
    void video.play().catch(failed);
    return () => {
      active = false;
      window.removeEventListener("pagehide", stopOnLeave);
      video.removeEventListener("error", failed);
      video.removeEventListener("ended", ended);
      video.pause();
      video.removeAttribute("src");
      video.load();
    };
  }, [source, request, idle, shot, onEnded, onError]);
  return (
    <div className="cast-video-stage" data-character-video={name}>
      {source && (
        <video
          key={`${source}/${request ?? 0}`}
          ref={ref}
          playsInline
          loop={idle}
          muted={!shot?.spoken}
          preload="metadata"
          poster={film.poster}
          aria-label={`${name} ${shot?.label ?? "대기 영상"}`}
          aria-hidden={hideMotion || undefined}
        />
      )}
      {children ??
        ((!source || hideMotion) && (
          <img src={film.poster} alt={`${name} 전신`} />
        ))}
      {idle && !reduced && !posterOnly && !children && (
        <button
          type="button"
          className="cast-video-toggle"
          onClick={() => {
            if (idleFailed) setIdleFailed(false);
            else setPauseIdle(!pauseIdle);
          }}
        >
          {idleFailed || pauseIdle ? "대기 영상 재생" : "대기 영상 일시 정지"}
        </button>
      )}
    </div>
  );
}
