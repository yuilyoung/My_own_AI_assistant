import type { CSSProperties, ReactNode } from "react";
import type { AvatarCharacter } from "./avatar-cast";

// Sagittal section in stage units. Each pair is the height of a landmark in
// the front painting and its forward depth relative to the neck attachment.
// On a forward rotation its extra vertical travel is depth * sin(pitch).
const profiles = {
  hana: [
    [3, 0],
    [39, 7],
    [77, 19],
    [92, 23],
    [111, 12],
    [124, 0],
  ],
  isol: [
    [4, 0],
    [43, 8],
    [83, 22],
    [100, 27],
    [128, 14],
    [148, 0],
  ],
  seorin: [
    [6, 0],
    [32, 5],
    [57, 13],
    [68, 16],
    [83, 7],
    [94, 0],
  ],
} satisfies Record<AvatarCharacter, number[][]>;

export function PaintedBowHead({
  character,
  id,
  children,
}: {
  character: AvatarCharacter;
  id: string;
  children: ReactNode;
}) {
  const profile = profiles[character];
  const band = (i: number) => `${id}-skull-band-${i}`;
  const painting = id + "-skull-paint";
  return (
    <>
      <defs>
        {profile.map(([y], i) => (
          <clipPath key={i} id={band(i)}>
            <rect
              x="-64"
              y={i ? y - 0.6 : -64}
              width="488"
              height={(profile[i + 1]?.[0] ?? 440) - (i ? y : -64) + 1.2}
            />
          </clipPath>
        ))}
      </defs>
      {profile.map(([y, depth], i) => {
        const next = profile[i + 1];
        return (
          <g
            key={i}
            className={i ? "narration__skull-band" : "narration__skull-crown"}
            style={
              {
                transformOrigin: `0px ${y}px`,
                "--band-depth": depth + "px",
                "--band-slope": next ? (next[1] - depth) / (next[0] - y) : 0,
                "--band-clip": `url(#${band(i)})`,
              } as CSSProperties
            }
          >
            <g className="narration__skull-window">
              {i ? (
                <use href={`#${painting}`} />
              ) : (
                <g id={painting}>{children}</g>
              )}
            </g>
          </g>
        );
      })}
    </>
  );
}
