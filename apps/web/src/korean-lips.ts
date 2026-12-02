import tracks from "./audio3d/korean-syllables.json";
import type { Cast3DVoice, Cast3DSample } from "./cast3d-audio";

export type Syllables = { text: string; start: number[]; end: number[] };
export type LipShape = { aperture: number; round: number };

// Jungseong in Unicode syllable order. Each pair is jaw aperture and rounding.
const vowels = [
  [1, 0],
  [0.72, 0],
  [1, 0.05],
  [0.72, 0],
  [0.83, 0.12],
  [0.65, 0],
  [0.83, 0.12],
  [0.65, 0],
  [0.66, 0.96],
  [0.86, 0.65],
  [0.7, 0.56],
  [0.52, 0.6],
  [0.62, 0.98],
  [0.43, 1],
  [0.68, 0.72],
  [0.56, 0.72],
  [0.4, 0.72],
  [0.44, 0.96],
  [0.43, 0.03],
  [0.45, 0.05],
  [0.43, 0],
];

export function articulationAt(
  track: Syllables,
  seconds: number,
): LipShape | undefined {
  const time = seconds * 1000;
  const i = track.end.findIndex((end) => end > time);
  if (i < 0 || time < track.start[i]) return undefined;
  const syllable = track.text.charCodeAt(i) - 0xac00;
  const initial = Math.floor(syllable / 588);
  const final = syllable % 28;
  const [aperture, round] = vowels[Math.floor((syllable % 588) / 28)];
  const phase = (time - track.start[i]) / (track.end[i] - track.start[i]);
  // Close the lips briefly for ㅁ, ㅂ, ㅃ and ㅍ. The coda check includes
  // the clusters ending in ㅁ or ㅂ. Interpolate toward the following vowel.
  const attack = [6, 7, 8, 17].includes(initial)
    ? Math.max(0, (phase - 0.08) / 0.25)
    : 1;
  const release = [10, 11, 14, 16, 17, 18, 26].includes(final)
    ? (1 - phase) / 0.23
    : 1;
  const weight = Math.min(1, attack, release);
  return { aperture: aperture * weight, round: round * weight };
}

export function sampleArticulation(
  character: Cast3DVoice,
  sample: Cast3DSample,
  seconds: number,
) {
  return articulationAt(tracks[`${character}-${sample}`], seconds);
}
