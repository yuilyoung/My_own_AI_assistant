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

// Filter buffers are allocated per rendered pixel. Include the sway of the
// longest loose hair layer, but leave the transparent lower stage out.
const bounds = {
  hana: { x: 84, y: -10, width: 198, height: 303 },
  isol: { x: 89, y: -10, width: 184, height: 191 },
  seorin: { x: 65, y: -10, width: 238, height: 127 },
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
          {...bounds[character]}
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
