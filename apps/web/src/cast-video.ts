import type { Cast3DId } from "./CastModel3D";
import type { MotionCue } from "./avatar-motion";
import type { Cast3DSample } from "./cast3d-audio";
import { cast3DIds } from "./cast3d-profiles";

export type CastFilm = {
  poster: string;
  idle: string;
  samples: Record<Cast3DSample, string>;
  motions: Partial<Record<MotionCue, string>>;
};
type CastMedia = { portrait?: string; film?: CastFilm };

const files = import.meta.glob<string>("./cast-video/*/*.{webp,mp4}", {
  eager: true,
  query: "?url",
  import: "default",
});
const manifests = import.meta.glob<unknown>("./cast-video/*/manifest.json", {
  eager: true,
  import: "default",
});

// Only the reviewed local pack can supply assets. The manifest cannot point to a different actor or host.
export function resolveCastMedia(
  id: Cast3DId,
  assets: Record<string, string>,
  manifest: unknown,
): CastMedia {
  const asset = (name: string) => assets[`./cast-video/${id}/${name}`];
  const portrait = asset("portrait.webp");
  const poster = asset("poster.webp");
  const idle = asset("idle.mp4");
  const greeting = asset("greeting.mp4");
  const intro = asset("intro.mp4");
  const dialogue = asset("dialogue.mp4");
  if (
    !manifest ||
    typeof manifest !== "object" ||
    !("version" in manifest) ||
    manifest.version !== 1 ||
    !("character" in manifest) ||
    manifest.character !== id ||
    !portrait ||
    !poster ||
    !idle ||
    !greeting ||
    !intro ||
    !dialogue
  )
    return { portrait };

  return {
    portrait,
    film: {
      poster,
      idle,
      samples: { greeting, intro, dialogue },
      motions: {
        bow: asset("bow.mp4"),
        greeting: asset("wave.mp4"),
        nod: asset("nod.mp4"),
        tilt: asset("tilt.mp4"),
        point: asset("point.mp4"),
      },
    },
  };
}

export const castMedia = Object.fromEntries(
  cast3DIds.map((id) => [
    id,
    resolveCastMedia(id, files, manifests[`./cast-video/${id}/manifest.json`]),
  ]),
) as Record<Cast3DId, CastMedia>;
