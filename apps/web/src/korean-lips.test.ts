import { expect, it } from "vitest";
import { articulationAt, type Syllables } from "./korean-lips";

it("closes a labial onset and coda, rounds 우, and opens wider on 아", () => {
  const track: Syllables = {
    text: "맘우아",
    start: [100, 350, 600],
    end: [300, 550, 800],
  };
  expect(articulationAt(track, 0.1)?.aperture).toBe(0);
  expect(articulationAt(track, 0.299)!.aperture).toBeLessThan(0.1);
  expect(articulationAt(track, 0.45)!.round).toBeGreaterThan(0.8);
  expect(articulationAt(track, 0.7)!.aperture).toBeGreaterThan(
    articulationAt(track, 0.45)!.aperture,
  );
  expect(articulationAt(track, 0.58)).toBeUndefined();
  expect(articulationAt(track, 1.0)).toBeUndefined();
});
