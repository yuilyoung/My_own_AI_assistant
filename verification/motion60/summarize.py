"""Join real media measurements and browser probes; require all results to match the release bytes."""

import argparse
import hashlib
import json
from pathlib import Path
from statistics import median

import numpy as np

actors = ("hana", "isol", "seorin", "doyun", "jihu", "hyeonu")
actions = (
    "idle",
    "bow",
    "wave",
    "point",
    "tilt",
    "nod",
    "greeting",
    "intro",
    "dialogue",
)
arg = argparse.ArgumentParser()
arg.add_argument("previous", type=Path)
arg.add_argument("current", type=Path)
arg.add_argument("audit", type=Path)
arg.add_argument("dest", type=Path)
arg.add_argument("--before-dist", required=True, type=Path)
arg.add_argument("--after-dist", required=True, type=Path)
args = arg.parse_args()


def get(path):
    return json.loads(path.read_text())


def load(name):
    return get(args.audit / name)


mi = {
    "baseline_commit": "3c81a18bd0ebd4734d2f465aee915373b4b9bf42",
    "clips": {},
    "movement": {},
    "optical_midpoints": {},
    "browser": {},
    "dialogue": {},
}
for cast, root, version in [
    (load("before-encoded.json"), args.previous, "before"),
    (load("after-encoded.json"), args.current, "after"),
]:
    files = {}
    dist = args.before_dist if version == "before" else args.after_dist
    assets = {
        hashlib.sha256(f.read_bytes()).hexdigest(): f.name
        for f in (dist / "assets").glob("*.mp4")
    }
    clips = [v[k] for v in cast.values() for k in actions]
    assert set(cast) == set(actors)
    for name, parts in cast.items():
        assert set(parts) == set(actions)
        for action, v in parts.items():
            source = (root / name / (action + ".mp4")).read_bytes()
            assert v["sha256"] == hashlib.sha256(source).hexdigest(), (
                version,
                name,
                action,
            )
            assert v["fps"] == ({"before": 30, "after": 60}[version]), (name, action)
            assert v["sha256"] in assets, (version, name, action, "missing from bundle")
            files[name + "/" + action] = {
                "sha256": v["sha256"],
                "frames": v["frames"],
                "bundled_file": assets[v["sha256"]],
            }
    mi["clips"][version] = {
        "count": len(files),
        "rate": clips[0]["fps"],
        "frames": sum(v["frames"] for v in clips),
        "films": files,
    }
    for ac in ["bow", "wave", "point", "nod", "tilt", "idle"]:
        curves = [cast[n][ac]["activity_curve_30hz"] for n in actors]
        n = min(map(len, curves))
        corr = float(
            np.median(np.corrcoef([v[:n] for v in curves])[np.triu_indices(6, 1)])
        )
        mi["movement"].setdefault(ac, {})[version] = {
            "cast_median_pairwise_correlation": round(corr, 3),
            "first_half_rise_s": {n: cast[n][ac]["half_rise_s"] for n in actors},
            "max_endpoint_mad": max(cast[n][ac]["neutral_join_mad"] for n in actors),
        }
    br = load("browser/" + version + "/playback.json")
    assert "error" not in br and len(br["samples"]) == 36
    for d in ["desktop", "mobile"]:
        v = [n for n in br["samples"] if n["device"] == d]
        assert len(v) == 18 and all(n["audio_bytes"] > 0 for n in v)
        mi["browser"].setdefault(version, {})[d] = {
            "release_entry": br["expected_script"],
            "timestamp_utc": br["at"],
            "samples": len(v),
            "median_presented_hz": round(median(i["presented_hz"] for i in v), 2),
            "min_presented_hz": min(i["presented_hz"] for i in v),
            "max_presented_hz": max(i["presented_hz"] for i in v),
            "dropped_frames": sum(n["dropped"] for n in v),
            "total_playback_quality_frames": sum(n["total"] for n in v),
            "samples_detail": [
                {
                    k: z[k]
                    for k in (
                        "actor",
                        "sample",
                        "presented_hz",
                        "media_seconds",
                        "audio_bytes",
                        "dropped",
                        "total",
                    )
                }
                for z in v
            ],
        }
        if version == "after":
            for reading in v:
                movie = files[reading["actor"] + "/" + reading["sample"]]
                assert reading["source"] == movie["bundled_file"], (reading, movie)
            switches = [s for s in br["switches"] if s["device"] == d]
            assert {z["arrived"] for z in switches} == set(actors) and all(
                z["paused"] and z["released"] and z["detached"] for z in switches
            )
            mi["browser"][version][d]["verified_switch_count"] = len(switches)
measurement = load("browser/after/compositor.json")
assert len(measurement["samples"]) == 36 and not measurement.get("error")
mi["compositor_probe"] = {
    "environment": measurement["environment"],
    "at": measurement["at"],
    "devices": {},
}
for device in ["desktop", "mobile"]:
    runs = [r for r in measurement["samples"] if r["device"] == device]
    assert len(runs) == 18
    for r in runs:
        assert (
            r["source"]
            == mi["clips"]["after"]["films"][r["actor"] + "/" + r["sample"]][
                "bundled_file"
            ]
        )
        assert r["last_presented"] - r["first_presented"] == r["submitted"]
    total = sum(r["total"] for r in runs)
    dropped = sum(r["dropped"] for r in runs)
    submitted = sum(r["submitted"] for r in runs)
    missed = sum(r["unobserved_callbacks"] for r in runs)
    mi["compositor_probe"]["devices"][device] = {
        "callbacks_median_hz": round(median(r["presented_hz"] for r in runs), 2),
        "submissions_median_hz": round(median(r["submitted_hz"] for r in runs), 2),
        "submissions_range_hz": [
            min(r["submitted_hz"] for r in runs),
            max(r["submitted_hz"] for r in runs),
        ],
        "frames_submitted": submitted,
        "unobserved_callbacks": missed,
        "unobserved_fraction": round(missed / submitted, 4),
        "total_playback_quality_frames": total,
        "dropped_frames": dropped,
        "drop_fraction": round(dropped / total, 4),
        "samples": runs,
    }
for wh, v in load("subframes.json").items():
    assert mi["clips"]["after"]["films"][wh]["sha256"] == v["sha256"]
    mi["optical_midpoints"][wh] = v
assert len(mi["optical_midpoints"]) == 12
for n in actors:
    s = load("speech/" + n + "-dialogue.json")
    assert (
        s["encoded_sha256"] == mi["clips"]["after"]["films"][n + "/dialogue"]["sha256"]
    ), n
    mi["dialogue"][n] = {
        k: s[k]
        for k in (
            "coverage",
            "gap_voiced",
            "gap_pause",
            "lip_channel",
            "lip_energy_correlation_0",
            "visual_lag_ms",
            "waveform_correlation",
            "offset_ms",
        )
    }
(args.dest / "cast-60fps-metrics.json").write_text(
    json.dumps(mi, indent=2, ensure_ascii=False) + "\n"
)
