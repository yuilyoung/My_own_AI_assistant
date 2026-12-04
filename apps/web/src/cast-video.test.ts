import { expect, it } from "vitest";
import { resolveCastMedia } from "./cast-video";

it("keeps the original portrait when footage is missing or belongs to another actor", () => {
  const folder = "./cast-video/isol/";
  const files = Object.fromEntries(
    [
      "portrait.webp",
      "poster.webp",
      "idle.mp4",
      "greeting.mp4",
      "intro.mp4",
      "dialogue.mp4",
      "wave.mp4",
    ].map((name) => [folder + name, "/assets/" + name]),
  );
  const manifest = { version: 1, character: "isol" };
  expect(resolveCastMedia("isol", files, manifest).film?.motions.greeting).toBe(
    "/assets/wave.mp4",
  );
  expect(
    resolveCastMedia("isol", files, { ...manifest, character: "hana" }),
  ).toEqual({ portrait: "/assets/portrait.webp" });
  delete files[folder + "dialogue.mp4"];
  expect(resolveCastMedia("isol", files, manifest)).toEqual({
    portrait: "/assets/portrait.webp",
  });
  expect(resolveCastMedia("hana", files, manifest).film).toBeUndefined();
});
