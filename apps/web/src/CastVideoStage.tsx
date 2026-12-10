import type { ReactNode } from "react";
import { useLayoutEffect, useRef, useState } from "react";
import { useReducedMotion } from "./useReducedMotion";
import { CastFrameSurface, retainCastFrame } from "./last-cast-frame";
import {
  matchReturn,
  playGestureReturn,
  releaseVideo,
  type GestureReturn,
} from "./cast-gesture-return";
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
  const surface = useRef<HTMLSpanElement>(null);
  const retired = useRef<GestureReturn | undefined>(undefined);
  const cancelPending = useRef<(() => void) | undefined>(undefined);
  const idle = !shot;
  const source =
    children || posterOnly || (idle && (pauseIdle || reduced || idleFailed))
      ? undefined
      : (shot?.url ?? film.idle);
  const hideMotion = Boolean(shot?.spoken && reduced);
  const still = reduced || (!children && !source);
  useLayoutEffect(() => {
    if (still) {
      cancelPending.current?.();
      surface.current?.replaceChildren();
    }
  }, [still]);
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
    let hold = () => {};
    let presentedTime: number | undefined;
    let cancelReturn: (() => void) | undefined;
    const stopOnLeave = () => {
      cancelPending.current?.();
      video.pause();
    };
    const ended = () => {
      if (active && !idle) onEnded?.();
    };
    video.addEventListener("ended", ended);
    video.addEventListener("error", failed);
    window.addEventListener("pagehide", stopOnLeave);
    video.src = source;
    const start = () => {
      cancelPending.current = undefined;
      if (!active) return;
      hold = retainCastFrame(
        video,
        surface.current,
        shot && !shot.spoken
          ? (time) => {
              presentedTime = time;
            }
          : undefined,
      );
      void video.play().catch(failed);
    };
    const outgoing = retired.current;
    retired.current = undefined;
    if (shot && outgoing && surface.current && !surface.current.hidden) {
      // Activate this exact player during the original click, before the silent
      // return. No incoming audio starts while the preceding pose is on screen.
      void video.play().catch(() => {});
      video.pause();
      cancelReturn = playGestureReturn(outgoing, surface.current, start);
      cancelPending.current = () => {
        cancelReturn?.();
        cancelPending.current = undefined;
        if (active) onEnded?.();
      };
    } else {
      if (outgoing) releaseVideo(outgoing.video);
      start();
    }
    return () => {
      active = false;
      cancelPending.current = undefined;
      cancelReturn?.();
      window.removeEventListener("pagehide", stopOnLeave);
      video.removeEventListener("error", failed);
      video.removeEventListener("ended", ended);
      hold();
      video.pause();
      const take =
        shot && !shot.spoken
          ? matchReturn(video, source, presentedTime)
          : undefined;
      if (take) {
        // Only a sibling shot committed in this same turn may borrow the silent
        // element. Stop, actor changes and unmount release it before the next paint.
        retired.current = take;
        queueMicrotask(() => {
          if (retired.current !== take) return;
          retired.current = undefined;
          releaseVideo(video);
        });
      } else releaseVideo(video);
    };
  }, [source, request, idle, shot, onEnded, onError]);
  return (
    <CastFrameSurface.Provider value={surface}>
      <div className="cast-video-stage" data-character-video={name}>
        {source && (
          <video
            key={`${source}/${request ?? 0}`}
            ref={ref}
            playsInline
            loop={idle}
            muted={!shot?.spoken}
            preload={shot ? "auto" : "metadata"}
            poster={film.poster}
            aria-label={`${name} ${shot?.label ?? "대기 영상"}`}
            aria-hidden={hideMotion || undefined}
          />
        )}
        {children ??
          ((!source || hideMotion) && (
            <img src={film.poster} alt={`${name} 전신`} />
          ))}
        <span
          ref={surface}
          className="cast-held-frame"
          aria-hidden="true"
          hidden={still}
        />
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
    </CastFrameSurface.Provider>
  );
}
