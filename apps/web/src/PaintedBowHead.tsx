import type { ReactNode } from "react";
import type { AvatarCharacter } from "./avatar-cast";
import hanaPitch from "./portraits/hana/turn-pitch.png";
import hanaYaw from "./portraits/hana/turn-yaw.png";
import isolPitch from "./portraits/isol/turn-pitch.png";
import isolYaw from "./portraits/isol/turn-yaw.png";
import seorinPitch from "./portraits/seorin/turn-pitch.png";
import seorinYaw from "./portraits/seorin/turn-yaw.png";

export const portraitViewMaps = {
  hana: [hanaPitch, hanaYaw],
  isol: [isolPitch, isolYaw],
  seorin: [seorinPitch, seorinYaw],
};

const stage = { x: 0, y: 0, width: 360, height: 360 } as const;

/** One continuous keyform for each view direction. The whorl, cheeks and jaw
 * describe different arcs. Eyes, lips and fringe keep their original registration. */
export function PaintedBowHead({
  character,
  id,
  children,
}: {
  character: AvatarCharacter;
  id: string;
  children: ReactNode;
}) {
  const [pitch, yaw] = portraitViewMaps[character];
  return (
    <>
      <defs>
        <filter
          id={id + "-face-turn"}
          x="-64"
          y="-64"
          width="488"
          height="520"
          filterUnits="userSpaceOnUse"
          primitiveUnits="userSpaceOnUse"
          colorInterpolationFilters="sRGB"
        >
          <feImage href={pitch} {...stage} result="pitch" />
          <feDisplacementMap
            in="SourceGraphic"
            in2="pitch"
            xChannelSelector="R"
            yChannelSelector="G"
            data-face-key="pitch"
            scale="0"
            result="nodded"
          />
          <feImage href={yaw} {...stage} result="yaw" />
          <feDisplacementMap
            in="nodded"
            in2="yaw"
            xChannelSelector="R"
            yChannelSelector="G"
            data-face-key="yaw"
            scale="0"
          />
        </filter>
      </defs>
      <g className="narration__face-turn">{children}</g>
    </>
  );
}
