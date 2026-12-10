"""Collect paired measurements after verifying exact published and browser-played movie hashes."""

import argparse
import json
from pathlib import Path
from statistics import median

from texture import ACTORS, TAKES


def read(path):
    return json.loads(path.read_text())


def compare(old, new, region):
    keys = ("p90_triplet_p95", "median_detail_p90", "p90_speed_px_per_frame")
    values = [(old[r][region], new[r][region]) for r in old if region in old[r]]
    scores = {
        key: [round(median(pair[i][key] for pair in values), 3) for i in (0, 1)]
        for key in keys
    }
    return {
        **scores,
        "clips_lower_residual": sum(b[keys[0]] < a[keys[0]] for a, b in values),
        "clips_compared": len(values),
    }


def verify_play(clips, browser):
    browser_summary = {}
    for profile, tested in browser["profiles"].items():
        sources = tested["sources"]
        played = {f"{s['actor']}/{s['take']}": s["sha256"] for s in sources}
        if played != {k: r["sha256"] for k, r in clips.items()}:
            raise ValueError(
                f"{profile} browser evidence does not match measured videos"
            )
        browser_summary[profile] = {
            "clips": len(played),
            "with_audio": sum(s["audio_bytes"] > 0 for s in sources),
            "min_presented_frames": min(s["submitted"] for s in sources),
            "old_sources_released": tested["old_sources_released"],
            "page_errors": tested["page_errors"],
        }
    return browser_summary


def report(args):
    old, new = read(args.before), read(args.after)
    required = {f"{actor}/{take}" for actor in ACTORS for take in TAKES}
    if set(old) != required or set(new) != required:
        raise ValueError("Expected two complete sets of 54 films")
    browser = {
        k: verify_play(clips, read(path))
        for k, clips, path in (
            ("before", old, args.old_browser),
            ("after", new, args.new_browser),
        )
    }
    summary = {}
    for label, keys in (
        ("all", required),
        *((t, sorted(k for k in required if k.endswith("/" + t))) for t in TAKES),
    ):
        left, right = ({k: s[k] for k in keys} for s in (old, new))
        regions = {
            r for k in keys for r in ("head", "garment", "hand_cuff") if r in left[k]
        }
        summary[label] = {reg: compare(left, right, reg) for reg in sorted(regions)}
    per_clip = {k: {"before": old[k], "after": new[k]} for k in sorted(required)}
    contacts = {"before": read(args.old_bows), "after": read(args.new_bows)}
    for key, clips in (("before", old), ("after", new)):
        for actor in ACTORS:
            if contacts[key][actor]["sha256"] != clips[f"{actor}/bow"]["sha256"]:
                raise ValueError(
                    f"{key}/{actor} bow registration and texture movies differ"
                )
    payload = {
        "order_in_arrays": ["before", "after"],
        "unit": "8-bit luma for texture, source pixels/frame for speed",
        "summary_per_take": summary,
        "bow_contacts": contacts,
        "guest_browser": browser,
        "per_clip": per_clip,
    }
    args.out.write_text(json.dumps(payload, ensure_ascii=False, indent=2) + "\n")


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    for name in (
        "before",
        "after",
        "old_bows",
        "new_bows",
        "old_browser",
        "new_browser",
        "out",
    ):
        parser.add_argument(name, type=Path)
    report(parser.parse_args())
