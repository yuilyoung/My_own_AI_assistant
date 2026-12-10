/** Retarget two explicitly calibrated Cubism pitch curves onto a painted bow. */
import { mkdir, readFile, writeFile } from "node:fs/promises";
import { join, resolve } from "node:path";
import { fileURLToPath, pathToFileURL } from "node:url";
import { parseArgs } from "node:util";

function cubic(a, b, c, d, t) {
  const u = 1 - t;
  return u ** 3 * a + 3 * t * u ** 2 * b + 3 * t ** 2 * u * c + t ** 3 * d;
}

// A cursor advances once across this take's keys while the 60 Hz clock advances.
function readCurve(motion, id) {
  const hits = motion.Curves.filter(
    (c) => c.Target === "Parameter" && c.Id === id,
  );
  if (hits.length !== 1)
    throw Error(`파라미터 ${id}의 곡선을 하나만 지정해야 합니다.`);
  const keys = hits[0].Segments;
  if (!Array.isArray(keys) || keys.length < 5 || !keys.every(Number.isFinite))
    throw Error(`유효하지 않은 곡선: ${id}`);
  const spans = [];
  let start = keys[0],
    value = keys[1];
  for (let i = 2; i < keys.length;) {
    const type = keys[i++];
    if (![0, 1, 2, 3].includes(type)) throw Error(`알 수 없는 세그먼트: ${id}`);
    const [x1, y1, x2, y2] = type === 1 ? keys.slice(i, i + 4) : [];
    if (type === 1) i += 4;
    const end = keys[i++],
      next = keys[i++];
    if (!(end > start) || !Number.isFinite(next))
      throw Error(`유효하지 않은 키 시각/값: ${id}`);
    if (type === 1 && (x1 < start || x1 > end || x2 < start || x2 > end))
      throw Error(`키 시각을 벗어나는 베지어 핸들: ${id}`);
    spans.push({ type, start, value, end, next, x1, y1, x2, y2 });
    start = end;
    value = next;
  }
  let index = 0;
  return (time) => {
    while (index < spans.length && time >= spans[index].end) index++;
    const s = spans[index];
    if (!s) return value;
    if (s.type === 2) return s.value;
    if (s.type === 3) return s.next;
    let t = Math.max(0, (time - s.start) / (s.end - s.start));
    if (s.type === 0) return s.value + t * (s.next - s.value);
    if (!motion.Meta.AreBeziersRestricted && t > 0) {
      let low = 0,
        high = 1;
      for (let n = 0; n < 40; n++) {
        t = (low + high) / 2;
        if (cubic(s.start, s.x1, s.x2, s.end, t) < time) low = t;
        else high = t;
      }
    }
    return cubic(s.value, s.y1, s.y2, s.next, t);
  };
}

export function importBow(
  motion,
  { head, body, from = 0, to = motion.Meta?.Duration },
) {
  const duration = motion.Meta?.Duration;
  if (
    motion.Version !== 3 ||
    !Number.isFinite(duration) ||
    !Array.isArray(motion.Curves)
  )
    throw Error("Cubism motion3.json 파일을 지정하세요.");
  if (!(
    Number.isFinite(from) &&
    Number.isFinite(to) &&
    from >= 0 &&
    from < to &&
    to <= duration
  ))
    throw Error("원본 시간 안에서 중립 → 인사 → 복귀 구간을 지정하세요.");
  if (head.id === body.id)
    throw Error("머리와 몸통에는 서로 다른 파라미터가 필요합니다.");
  const last = Math.ceil((to - from) * 60 - 1e-9);
  if (last < 1) throw Error("테이크가 비어 있습니다.");
  function channel({ id, excursion }) {
    if (!id || !Number.isFinite(excursion) || !excursion)
      throw Error("각 축에 ID와 부호 있는 숙임 변화량이 필요합니다.");
    const sample = readCurve(motion, id);
    const rest = sample(from);
    const frames = Array.from(
      { length: last + 1 },
      (_, i) =>
        +Math.min(
          1,
          Math.max(0, (sample(Math.min(from + i / 60, to)) - rest) / excursion),
        ).toFixed(6),
    );
    if (!frames.some((v) => v > 0))
      throw Error(`${id}의 숙임 부호·구간을 확인하세요.`);
    // A rise past the starting angle also leaves neutral, even though the
    // downward-only painted curve clips that direction to zero.
    if (Math.abs((sample(to) - rest) / excursion) > 0.025)
      throw Error(`${id}이 중립으로 돌아온 구간까지 선택하세요.`);
    frames[last] = 0;
    return frames;
  }
  return { fps: 60, bowHead: channel(head), hipHinge: channel(body) };
}

async function main() {
  const { values, positionals } = parseArgs({
    allowPositionals: true,
    options: {
      actor: { type: "string" },
      head: { type: "string" },
      body: { type: "string" },
      from: { type: "string" },
      to: { type: "string" },
      "out-dir": { type: "string" },
      help: { type: "boolean" },
    },
  });
  if (
    values.help ||
    positionals.length !== 1 ||
    !["hana", "isol", "seorin"].includes(values.actor)
  ) {
    console.error(
      "node scripts/import-nizima-bow.mjs TAKE.motion3.json --actor hana|isol|seorin --head ParamAngleY=-22 --body ParamBodyAngleY=-7 [--from seconds] [--to seconds] [--out-dir folder]",
    );
    process.exitCode = values.help ? 0 : 1;
    return;
  }
  function axis(option) {
    const [id, excursion] =
      /^([^=]+)=([^=]+)$/.exec(option ?? "")?.slice(1) ?? [];
    return { id, excursion: Number(excursion) };
  }
  const take = importBow(JSON.parse(await readFile(positionals[0], "utf8")), {
    head: axis(values.head),
    body: axis(values.body),
    from: values.from === undefined ? undefined : Number(values.from),
    to: values.to === undefined ? undefined : Number(values.to),
  });
  const dir =
    values["out-dir"] ??
    fileURLToPath(new URL("../apps/web/src/recorded-bows/", import.meta.url));
  await mkdir(dir, { recursive: true });
  const out = join(dir, values.actor + ".json");
  await writeFile(out, JSON.stringify(take) + "\n", { flag: "wx" });
  console.log(`${out} · ${take.bowHead.length}개 표본 · 60Hz`);
}

if (
  process.argv[1] &&
  import.meta.url === pathToFileURL(resolve(process.argv[1])).href
) {
  main().catch((error) => {
    console.error(error.message);
    process.exitCode = 1;
  });
}
