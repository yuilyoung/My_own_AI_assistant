import type { AvatarCharacter } from "./avatar-cast";
import {
  authoredGestures,
  gestureFrameRate,
  sampleGesture,
} from "./authored-gestures";

type RecordedBow = { fps: number; bowHead: number[]; hipHinge: number[] };
const recordings = import.meta.glob<RecordedBow>(
  "./recorded-bows/{hana,isol,seorin}.json",
  {
    eager: true,
    import: "default",
  },
);

/** Only the painted stage opts into these two author-calibrated channels. */
export function recordedBowFor(character: AvatarCharacter, takes = recordings) {
  const take = takes[`./recorded-bows/${character}.json`];
  if (!take) return undefined;
  const last = take.bowHead.length - 1;
  if (
    take.fps !== gestureFrameRate ||
    last < 1 ||
    take.hipHinge.length !== last + 1
  )
    throw Error(`Invalid recorded bow for ${character}`);
  const defaultLength = (authoredGestures.bow.length - 1) / gestureFrameRate;
  // Weight transfer, gaze and the other hand-authored channels follow take phase.
  // Give only the two measured channels their own values and original clock.
  return take.bowHead.map((bowHead, i) => {
    const base = sampleGesture("bow", (i / last) * defaultLength);
    return { ...base, bowHead, hipHinge: take.hipHinge[i] };
  });
}
