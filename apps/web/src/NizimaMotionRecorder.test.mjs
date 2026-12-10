// @vitest-environment node
import { describe, it, expect, vi } from "vitest";
import { recordMotion } from "../../../scripts/record-nizima-motion.mjs";

// Synthetic peer follows the published nLPlugin 1.0.0 envelopes. It exercises
// timestamps, permission events and selection independently of a local install.
class LocalPeer extends globalThis.EventTarget {
  requests = [];
  closed = false;
  constructor(reply) {
    super();
    this.reply = reply;
    globalThis.queueMicrotask(() =>
      this.dispatchEvent(new globalThis.Event("open")),
    );
  }
  message(Type, Method, Data, Id, Timestamp) {
    this.dispatchEvent(
      new globalThis.MessageEvent("message", {
        data: JSON.stringify({
          nLPlugin: "1.0.0",
          Type,
          Method,
          Data,
          Id,
          Timestamp,
        }),
      }),
    );
  }
  frame(time, pairs) {
    const Models = [
      { ModelId: "other", CubismParameterValues: [{ Id: "wrong", Value: 99 }] },
      {
        ModelId: "7",
        CubismParameterValues: pairs.map(([Id, Value]) => ({ Id, Value })),
      },
    ];
    this.message("Event", "NotifyFrameUpdated", { Models }, null, time);
  }
  send(bytes) {
    const r = JSON.parse(bytes);
    expect(r.nLPlugin).toBe("1.0.0");
    expect(r.Type).toBe("Request");
    expect(r.Timestamp).toBeGreaterThan(0);
    this.requests.push(r);
    globalThis.queueMicrotask(() => this.reply.call(this, r));
  }
  close() {
    this.closed = true;
  }
}
function defaultReply(r) {
  const data = {
    RegisterPlugin: { Token: "synthetic-token" },
    EstablishConnection: { Enabled: true },
    GetCurrentModelId: { ModelId: "7", SceneId: "5" },
  };
  this.message("Response", r.Method, data[r.Method] ?? {}, r.Id);
  if (r.Method === "RegisterPlugin")
    this.message("Event", "NotifyEnabledChanged", { Enabled: true });
}

describe("recording a selected local nizima LIVE model", () => {
  it("waits for the owner's permission, filters the model and retains uneven frame times and held keys", async () => {
    const saveToken = vi.fn();
    const peer = new LocalPeer(function (r) {
      defaultReply.call(this, r);
      if (r.Method === "NotifyFrameUpdated") {
        for (const [ts, v] of [
          [1000, 0],
          [1020, 3],
          [1040, 3],
          [1060, 3],
          [1125, 8],
        ]) {
          this.frame(ts, [
            ["ParamAngleY", v],
            ["ParamBodyAngleY", 0],
          ]);
        }
      }
    });
    const { modelId, samples, motion } = await recordMotion(peer, {
      seconds: 0.12,
      saveToken,
    });
    expect(peer.requests.map((r) => r.Method)).toEqual([
      "RegisterPlugin",
      "NotifyCurrentModelChanged",
      "GetCurrentModelId",
      "NotifyFrameUpdated",
    ]);
    expect(saveToken).toHaveBeenCalledWith("synthetic-token");
    expect(peer.closed).toBe(true);
    expect([modelId, samples]).toEqual(["7", 5]);
    expect(motion.Meta).toMatchObject({
      Duration: 0.125,
      Fps: 32,
      CurveCount: 2,
      TotalPointCount: 6,
      TotalSegmentCount: 4,
      Loop: false,
    });
    expect(motion.Curves).toEqual([
      {
        Target: "Parameter",
        Id: "ParamAngleY",
        Segments: [0, 0, 0, 0.02, 3, 0, 0.06, 3, 0, 0.125, 8],
      },
      {
        Target: "Parameter",
        Id: "ParamBodyAngleY",
        Segments: [0, 0, 0, 0.125, 0],
      },
    ]);
  });
  it("checks the selection again after a stale reply and keeps timestamped frames that preceded the subscription acknowledgment", async () => {
    let selectionQueries = 0;
    const peer = new LocalPeer(function (r) {
      if (r.Method === "GetCurrentModelId" && ++selectionQueries === 1) {
        this.message("Event", "NotifyCurrentModelChanged", { ModelId: "7" });
        this.message(
          "Response",
          r.Method,
          { ModelId: "stale", SceneId: "5" },
          r.Id,
        );
      } else if (r.Method === "NotifyFrameUpdated") {
        this.frame(1730000000050, [["ParamAngleX", -8]]);
        this.frame(1730000000075, [["ParamAngleX", 7]]);
        defaultReply.call(this, r);
        this.frame(1730000000130, [["ParamAngleX", 3]]);
      } else defaultReply.call(this, r);
    });
    const { modelId, motion } = await recordMotion(peer, {
      seconds: 0.075,
      token: "synthetic-valid",
      saveToken: vi.fn(),
    });
    expect(selectionQueries).toBe(2);
    expect(modelId).toBe("7");
    expect(motion.Curves[0].Segments).toEqual([0, -8, 0, 0.025, 7, 0, 0.08, 3]);
  });
  it("renews only an invalid token and rejects an actor switch mid-take", async () => {
    const peer = new LocalPeer(function (r) {
      if (r.Method === "EstablishConnection") {
        expect(r.Data.Token).toBe("synthetic-expired");
        this.message("Error", r.Method, { ErrorType: "InvalidToken" }, r.Id);
      } else {
        defaultReply.call(this, r);
        if (r.Method === "NotifyFrameUpdated") {
          this.frame(1000, [["ParamBodyAngleY", 4]]);
          this.message("Event", "NotifyCurrentModelChanged", {
            ModelId: "other",
          });
        }
      }
    });
    await expect(
      recordMotion(peer, {
        seconds: 1,
        token: "synthetic-expired",
        saveToken: vi.fn(),
      }),
    ).rejects.toThrow("모델이 변경");
    expect(peer.closed).toBe(true);
  });
  it("stops on revoked permission and on a changed parameter set without emitting a partial motion", async () => {
    for (const revoke of [true, false]) {
      const peer = new LocalPeer(function (r) {
        defaultReply.call(this, r);
        if (r.Method === "NotifyFrameUpdated") {
          this.frame(2000, [["head", 0]]);
          if (revoke)
            this.message("Event", "NotifyEnabledChanged", { Enabled: false });
          else this.frame(2020, [["body", 5]]);
        }
      });
      await expect(
        recordMotion(peer, {
          seconds: 1,
          token: "synthetic-valid",
          saveToken: vi.fn(),
        }),
      ).rejects.toThrow(revoke ? "권한" : "파라미터 구성");
      expect(peer.requests[0].Method).toBe("EstablishConnection");
      expect(peer.closed).toBe(true);
    }
  });
});
