// Copy to the root of the pinned temporary CubismWebFramework checkout. See README.
import { readFileSync } from "node:fs";
import { basename } from "node:path";
import { CubismIdManager } from "./src/id/cubismidmanager";
import { CubismFramework } from "./src/live2dcubismframework";
import { CubismMotion, sampleStudyCurve } from "./src/motion/cubismmotion";
import { Value } from "./src/utils/cubismjson";

// Use the actual Cubism JSON tables and parameter-ID registry. Sampling the
// authored curve requires neither a MOC instance nor the Core's GPU renderer.
Value.staticInitializeNotForClientCall();
const ids = new CubismIdManager();
CubismFramework.getIdManager = () => ids;
const channels = new Set(["ParamArmRB", "ParamHandAngleR", "ParamBodyAngleY", "ParamAngleY"]);
// Optional verification of the app authoring CLI's two-channel Haru retarget.
function verifyNative(data: any, file: string) {
  const take = JSON.parse(readFileSync(file, "utf8"));
  const from = 1, to = 4.5, fps = 60, frames = Math.round((to - from) * fps) + 1;
  if (take.fps !== fps || take.bowHead.length !== frames || take.hipHinge.length !== frames)
    throw Error("Unexpected native sample clock");
  let maxError = 0;
  const peaks: Record<string, number> = {};
  const endpoints: Record<string, number[]> = {};
  for (const [name, id, down] of [
    ["bowHead", "ParamAngleY", -22],
    ["hipHinge", "ParamBodyAngleY", -7],
  ] as const) {
    const index = data.curves.findIndex((curve: any) => curve.id.getString() === id);
    const read = (sec: number) => sampleStudyCurve(data, index, sec, false, data.duration);
    const first = read(from), last = read(to);
    endpoints[name] = [first, last];
    if (Math.abs(first) > 0.000001 || Math.abs(last) > 0.000001)
      throw Error("Haru reference must begin and end at the model's neutral pose");
    for (let frame = 0; frame < frames; frame++) {
      const expected = Math.min(1, Math.max(0, (read(from + frame / fps) - first) / down));
      maxError = Math.max(maxError, Math.abs(take[name][frame] - expected));
    }
    peaks[name] = take[name].indexOf(Math.max(...take[name]));
  }
  if (!(maxError <= 0.0000005) || peaks.bowHead !== 150 || peaks.hipHinge !== 146)
    throw Error("Native transform disagrees with official Cubism curves");
  return { from, to, hz: fps, frames, checkedValues: 2 * frames, endpoints, peaks, maxError };
}
const reports = [];
for (const file of process.argv.slice(2)) {
  const bytes = readFileSync(file);
  const buffer = bytes.buffer.slice(bytes.byteOffset, bytes.byteOffset + bytes.byteLength);
  const motion = CubismMotion.create(buffer, bytes.length, null, null, true);
  const data = motion["_motionData"];
  const rows = data.curves.flatMap((curve, index) => {
    const channel = curve.id.getString();
    if (!channels.has(channel)) return [];
    const samples = Array.from({ length: Math.ceil(data.duration * 60) + 1 }, (_, frame) =>
      sampleStudyCurve(data, index, Math.min(frame / 60, data.duration), false, data.duration));
    const min = Math.min(...samples), max = Math.max(...samples);
    const seconds = (frame) => +(frame / 60).toFixed(3);
    return [{ channel, min, minTime: seconds(samples.indexOf(min)), max, maxTime: seconds(samples.indexOf(max)),
      at3_433: +samples[206].toFixed(3), at3_500: +samples[210].toFixed(3) }];
  });
  const native = process.env.HARU_NATIVE_BOW && basename(file) === "m26.json"
    ? verifyNative(data, process.env.HARU_NATIVE_BOW) : undefined;
  reports.push({ file: basename(file), sourceFps: data.fps, sampleHz: 60, duration: data.duration, curves: data.curveCount, rows, native });
}
console.log(JSON.stringify(reports, null, 2));
