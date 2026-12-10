import { useContext, useId, useLayoutEffect, useRef, useState } from "react";
import { CastFrameSurface, retainCastFrame } from "./last-cast-frame";
import type { MotionCue } from "./avatar-motion";
import type { Cast3DId } from "./CastModel3D";
import { castMedia } from "./cast-video";
import { useReducedMotion } from "./useReducedMotion";
import layout from "./cast-live/layout.json";
import tracking from "./cast-live/tracks.json";
import "./LiveCastPortrait.css";

const images = import.meta.glob<string>("./cast-live/*/*.webp", {
  eager: true,
  query: "?url",
  import: "default",
});
type Action = "idle" | "nod" | "tilt";
type Track = { fps: number; sha256: string; frames: number[][] };
const tracks: Record<Cast3DId, Partial<Record<Action, Track>>> = tracking;
type Props = {
  actor: Cast3DId;
  name: string;
  level: number;
  brightness: number;
  gesture?: MotionCue;
};

export function LiveCastPortrait(props: Props) {
  return <TrackedPortrait key={props.actor} {...props} />;
}

function TrackedPortrait({ actor, name, level, brightness, gesture }: Props) {
  const reduced = useReducedMotion();
  const mask = useId();
  const surface = useContext(CastFrameSurface);
  const anchor = useRef<SVGGElement>(null);
  const mouth = useRef<SVGSVGElement>(null);
  const video = useRef<HTMLVideoElement>(null);
  const film = castMedia[actor].film;
  const [failed, setFailed] = useState<string>();
  const cue: Action =
    gesture === "nod" || gesture === "tilt" ? gesture : "idle";
  const [sequence, setSequence] = useState({ requested: cue, playing: cue });
  const playing = sequence.playing;
  const action: Action =
    playing !== "idle" &&
    tracks[actor][playing] &&
    film?.motions[playing] &&
    film.motions[playing] !== failed
      ? playing
      : "idle";
  if (sequence.requested !== cue) {
    // Let an in-progress nod or tilt finish at neutral. Cue updates between
    // syllables must not restart the body decoder or the mouth's smoothing.
    setSequence({ requested: cue, playing: action === "idle" ? cue : action });
  }
  const track = tracks[actor][action];
  const clip = action === "idle" ? film?.idle : film?.motions[action];
  const source = !reduced && track && clip !== failed ? clip : undefined;
  const body = images[`./cast-live/${actor}/body.webp`];
  const pose = useRef({ actor, opening: 0, rounding: 0.5, time: 0 });
  const { x, y, w, h } = layout[actor];

  useLayoutEffect(() => {
    const player = video.current;
    const group = anchor.current;
    if (!group) return;
    group.removeAttribute("transform");
    if (!player || !source || !track) {
      surface?.current?.replaceChildren();
      return;
    }
    let active = true;
    const follow = (time: number) => {
      if (!active) return;
      const index = Math.min(
        track.frames.length - 1,
        Math.max(0, Math.floor(time * track.fps + 0.0001)),
      );
      group.setAttribute(
        "transform",
        `matrix(${track.frames[index].join(" ")})`,
      );
    };
    const reject = () => {
      if (active) setFailed(source);
    };
    const metadata = () => {
      if (
        player.videoWidth !== 384 ||
        player.videoHeight !== 640 ||
        Math.abs(player.duration * track.fps - track.frames.length) > 1
      )
        reject();
    };
    const pause = () => player.pause();
    player.addEventListener("loadedmetadata", metadata);
    player.addEventListener("error", reject);
    window.addEventListener("pagehide", pause);
    player.src = source;
    const hold = retainCastFrame(player, surface?.current, follow);
    void player.play().catch(reject);
    return () => {
      active = false;
      player.removeEventListener("loadedmetadata", metadata);
      player.removeEventListener("error", reject);
      window.removeEventListener("pagehide", pause);
      hold();
      player.pause();
      player.removeAttribute("src");
      player.load();
      group.removeAttribute("transform");
    };
  }, [source, track, surface]);

  useLayoutEffect(() => {
    const node = mouth.current;
    const group = anchor.current;
    if (!node || !group) return;
    const current = pose.current;
    const invalid = !Number.isFinite(level) || reduced;
    if (actor !== current.actor || invalid) {
      Object.assign(current, { actor, opening: 0, rounding: 0.5, time: 0 });
      node.setAttribute("viewBox", `0 0 ${w} ${h}`);
      group.setAttribute("opacity", "0");
    }
    if (invalid) return;
    const target = Math.sqrt(Math.min(1, Math.max(0, (level - 0.025) / 0.975)));
    const rounding = Number.isFinite(brightness)
      ? 1 - Math.max(0, Math.min(1, brightness))
      : 0.5;
    let frame = 0;
    const update = (time: number) => {
      const dt =
        current.time > 0 ? Math.min(80, Math.max(0, time - current.time)) : 16;
      current.time = time;
      // A gap between syllables releases the jaw over a few frames instead
      // of instantly removing a fully open mouth.
      const response = target < current.opening ? 52 : 35;
      current.opening +=
        (target - current.opening) * (1 - Math.exp(-dt / response));
      current.rounding +=
        (rounding - current.rounding) * (1 - Math.exp(-dt / 80));
      const column = Math.round(current.opening * 7);
      const row = column === 0 ? 0 : Math.round(current.rounding * 2);
      group.setAttribute("opacity", column === 0 ? "0" : "1");
      node.setAttribute("viewBox", `${column * w} ${row * h} ${w} ${h}`);
      if (
        Math.abs(current.opening - target) > 0.006 ||
        Math.abs(current.rounding - rounding) > 0.01
      )
        frame = requestAnimationFrame(update);
    };
    update(performance.now());
    return () => cancelAnimationFrame(frame);
  }, [actor, level, brightness, w, h, reduced]);

  return (
    <div
      className="live-cast-portrait"
      role="img"
      aria-label={`${name} 전신`}
      data-live-portrait={actor}
    >
      {source ? (
        <video
          ref={video}
          key={source}
          playsInline
          muted
          loop={action === "idle"}
          poster={body}
          data-live-track={action}
          aria-hidden="true"
          onEnded={() =>
            setSequence({
              requested: cue,
              playing: action === cue ? "idle" : cue,
            })
          }
        />
      ) : (
        <img src={body} alt="" />
      )}
      <svg viewBox="0 0 384 640" aria-hidden="true">
        <defs>
          <radialGradient id={mask + "-feather"}>
            <stop offset="60%" stopColor="white" />
            <stop offset="100%" stopColor="black" />
          </radialGradient>
          <mask
            id={mask}
            maskUnits="userSpaceOnUse"
            x={x}
            y={y}
            width={w}
            height={h}
          >
            <ellipse
              cx={x + w * 0.5}
              cy={y + h * 0.57}
              rx={w * 0.4}
              ry={h * 0.32}
              fill={`url(#${mask}-feather)`}
            />
          </mask>
        </defs>
        <g ref={anchor} className="live-cast-anchor" opacity="0">
          <g mask={`url(#${mask})`}>
            <svg
              className="live-cast-mouth"
              ref={mouth}
              x={x}
              y={y}
              width={w}
              height={h}
              viewBox={`0 0 ${w} ${h}`}
              overflow="hidden"
            >
              <image
                href={images[`./cast-live/${actor}/mouth.webp`]}
                width={w * 8}
                height={h * 3}
              />
            </svg>
          </g>
        </g>
      </svg>
    </div>
  );
}
