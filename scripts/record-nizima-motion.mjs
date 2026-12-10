/** Record the selected local nizima LIVE model's Cubism parameters as motion3.json. */
import { on, once } from "node:events";
import { mkdir, readFile, writeFile } from "node:fs/promises";
import { homedir } from "node:os";
import { dirname, join, resolve } from "node:path";
import { pathToFileURL } from "node:url";
import { parseArgs } from "node:util";

const pluginName = "My own AI assistant motion recorder";
const protocol = "1.0.0";

function makeMotion(frames) {
  const duration = frames.at(-1).time;
  const curves = [...frames[0].values.keys()].map((id) => {
    const segments = [0, frames[0].values.get(id)];
    for (let i = 1; i < frames.length; i++) {
      // Keep both ends of a stationary interval. Interior equal keys add no motion.
      const value = frames[i].values.get(id);
      if (
        value === frames[i - 1].values.get(id) &&
        value === frames[i + 1]?.values.get(id)
      )
        continue;
      segments.push(0, frames[i].time, value);
    }
    return { Target: "Parameter", Id: id, Segments: segments };
  });
  const segments = curves.reduce(
    (sum, curve) => sum + (curve.Segments.length - 2) / 3,
    0,
  );
  return {
    Version: 3,
    Meta: {
      Duration: duration,
      Fps: Math.round(((frames.length - 1) / duration) * 100) / 100,
      Loop: false,
      AreBeziersRestricted: true,
      CurveCount: curves.length,
      TotalSegmentCount: segments,
      TotalPointCount: segments + curves.length,
      UserDataCount: 0,
      TotalUserDataSize: 0,
    },
    Curves: curves,
  };
}

export async function recordMotion(
  socket,
  { seconds, token, saveToken, status = () => {} },
) {
  if (!Number.isFinite(seconds) || seconds <= 0)
    throw Error("녹화 시간은 양수여야 합니다.");
  const controller = new AbortController();
  const messages = on(socket, "message", { signal: controller.signal });
  let timer;
  const deadline = (ms, message) => {
    clearTimeout(timer);
    timer = setTimeout(() => controller.abort(Error(message)), ms);
  };
  const closed = () =>
    controller.abort(Error("nizima LIVE 연결이 종료됐습니다."));
  socket.addEventListener("close", closed);
  socket.addEventListener("error", closed);

  let modelId;
  let selectionGeneration = 0;
  const frameEventsBeforeAck = [];
  let enabled = false;
  let readingModel = false;
  let sequence = 0;
  async function receive() {
    const {
      value: [event],
    } = await messages.next();
    const message = JSON.parse(event.data);
    message.receivedAt = event.timeStamp;
    if (message.nLPlugin !== protocol)
      throw Error("nizima LIVE Plugin API 버전이 다릅니다.");
    if (message.Type === "Event" && message.Method === "NotifyEnabledChanged") {
      enabled = message.Data.Enabled === true;
      if (!enabled && readingModel)
        throw Error("녹화 중 플러그인 권한이 해제됐습니다.");
    }
    if (
      message.Type === "Event" &&
      message.Method === "NotifyCurrentModelChanged"
    ) {
      selectionGeneration++;
      if (modelId && modelId !== message.Data.ModelId)
        throw Error("녹화 중 선택된 모델이 변경됐습니다.");
    }
    return message;
  }
  async function request(method, data = {}) {
    const id = String(++sequence);
    socket.send(
      JSON.stringify({
        nLPlugin: protocol,
        Timestamp: Date.now(),
        Id: id,
        Type: "Request",
        Method: method,
        Data: data,
      }),
    );
    for (;;) {
      const message = await receive();
      if (
        method === "NotifyFrameUpdated" &&
        message.Method === method &&
        message.Type === "Event"
      )
        frameEventsBeforeAck.push(message);
      if (message.Id !== id || message.Method !== method) continue;
      if (message.Type === "Response") return message.Data ?? {};
      if (message.Type === "Error") {
        const error = Error(
          `${method}: ${message.Data?.ErrorType || "nizima LIVE 오류"}`,
        );
        error.code = message.Data?.ErrorType;
        throw error;
      }
    }
  }
  try {
    deadline(15000, "로컬 nizima LIVE 플러그인 주소·포트를 확인하세요.");
    await once(socket, "open", { signal: controller.signal });
    if (token) {
      try {
        const data = await request("EstablishConnection", {
          Name: pluginName,
          Token: token,
        });
        enabled ||= data.Enabled === true;
      } catch (error) {
        if (error.code !== "InvalidToken") throw error;
        token = undefined;
      }
    }
    if (!token) {
      const registration = await request("RegisterPlugin", {
        Name: pluginName,
        Version: "1.0.0",
      });
      if (typeof registration.Token !== "string" || !registration.Token)
        throw Error("플러그인 등록 토큰이 없습니다.");
      await saveToken(registration.Token);
    }
    if (!enabled) {
      status(
        "nizima LIVE의 플러그인 매니저에서 motion recorder를 활성화하세요.",
      );
      deadline(180000, "플러그인 활성화 대기 시간이 지났습니다.");
      while (!enabled) await receive();
    }
    deadline(15000, "nizima LIVE에서 선택한 모델의 프레임을 받을 수 없습니다.");
    readingModel = true;
    await request("NotifyCurrentModelChanged", { Enabled: true });
    // A current-model query can cross a model-selection event on the wire.
    // Ask again before fixing the capture identity to a potentially stale ID.
    let queriedGeneration;
    do {
      queriedGeneration = selectionGeneration;
      const selected = await request("GetCurrentModelId");
      if (queriedGeneration === selectionGeneration) modelId = selected.ModelId;
    } while (queriedGeneration !== selectionGeneration);
    if (typeof modelId !== "string" || !modelId)
      throw Error("선택된 모델을 확인하세요.");
    await request("NotifyFrameUpdated", { Enabled: true });
    status(`모델 ${modelId}의 모션을 녹화합니다.`);
    const frames = [];
    let firstTime;
    let useServerTime;
    const early = frameEventsBeforeAck.values();
    while (true) {
      const message = early.next().value ?? (await receive());
      if (message.Type !== "Event" || message.Method !== "NotifyFrameUpdated")
        continue;
      const model = message.Data.Models.find(
        (entry) => entry.ModelId === modelId,
      );
      if (!model) throw Error("선택한 모델의 프레임이 사라졌습니다.");
      const values = new Map();
      for (const { Id, Value } of model.CubismParameterValues) {
        if (
          typeof Id !== "string" ||
          !Id ||
          !Number.isFinite(Value) ||
          values.has(Id)
        ) {
          throw Error("Cubism 파라미터 ID 또는 수치가 잘못됐습니다.");
        }
        values.set(Id, Value);
      }
      if (!values.size) throw Error("녹화할 Cubism 파라미터가 없습니다.");
      if (!frames.length) {
        useServerTime = Number.isFinite(message.Timestamp);
        firstTime = useServerTime ? message.Timestamp : message.receivedAt;
        deadline(
          (seconds + 5) * 1000,
          "서로 다른 시간의 프레임을 충분히 받지 못했습니다.",
        );
      }
      const timestamp = useServerTime ? message.Timestamp : message.receivedAt;
      const time = frames.length ? (timestamp - firstTime) / 1000 : 0;
      const previous = frames.at(-1);
      if (!Number.isFinite(time) || (previous && time < previous.time)) {
        throw Error("녹화 중 프레임 시계가 변경됐습니다.");
      }
      if (
        previous &&
        (values.size !== previous.values.size ||
          [...values.keys()].some((k) => !previous.values.has(k)))
      ) {
        throw Error("녹화 중 모델의 파라미터 구성이 변경됐습니다.");
      }
      if (previous?.time === time) frames[frames.length - 1] = { time, values };
      else frames.push({ time, values });
      if (time >= seconds)
        return { modelId, samples: frames.length, motion: makeMotion(frames) };
    }
  } catch (error) {
    throw controller.signal.aborted ? controller.signal.reason : error;
  } finally {
    clearTimeout(timer);
    await messages.return();
    socket.removeEventListener("close", closed);
    socket.removeEventListener("error", closed);
    socket.close();
  }
}

async function main() {
  const { values } = parseArgs({
    options: {
      out: { type: "string" },
      seconds: { type: "string", default: "5" },
      port: { type: "string", default: "22022" },
      help: { type: "boolean" },
    },
  });
  if (values.help || !values.out) {
    console.error(
      "node scripts/record-nizima-motion.mjs --out bow.motion3.json [--seconds 5] [--port 22022]",
    );
    process.exitCode = values.help ? 0 : 1;
    return;
  }
  const port = Number(values.port),
    seconds = Number(values.seconds);
  if (!Number.isInteger(port) || port < 1 || port > 65535)
    throw Error("포트 번호를 확인하세요.");
  if (
    !Number.isFinite(seconds) ||
    seconds <= 0 ||
    !values.out.endsWith(".motion3.json")
  ) {
    throw Error("양수인 녹화 시간과 .motion3.json 출력 경로를 사용하세요.");
  }
  const tokenFile = join(
    process.env.LOCALAPPDATA || homedir(),
    ".my-own-ai-assistant",
    "nizima-plugin-token",
  );
  let token;
  try {
    token = await readFile(tokenFile, "utf8");
  } catch (error) {
    if (error.code !== "ENOENT") throw error;
  }
  const session = await recordMotion(new WebSocket(`ws://localhost:${port}/`), {
    seconds,
    token,
    status: console.error,
    saveToken: async (newToken) => {
      await mkdir(dirname(tokenFile), { recursive: true, mode: 0o700 });
      await writeFile(tokenFile, newToken, { mode: 0o600 });
    },
  });
  await writeFile(values.out, JSON.stringify(session.motion) + "\n", {
    flag: "wx",
  });
  console.log(
    `${values.out} · 모델 ${session.modelId} · ${session.samples}개 표본 · ${session.motion.Meta.Duration}초 · 실측 ${session.motion.Meta.Fps}Hz`,
  );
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
