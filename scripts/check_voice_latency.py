"""Score manually marked acoustic response intervals, not device authenticity."""

import argparse
import json
import math
from pathlib import Path

MODES = ("assistant", "companion")
MIN_PER_MODE = 10
TARGET_MS = 1000


def evaluate(data):
    if not isinstance(data, dict) or set(data) != {"sample_rate_hz", "attempts"}:
        raise ValueError("Expected sample_rate_hz and attempts only")
    rate = data["sample_rate_hz"]
    attempts = data["attempts"]
    if type(rate) is not int or not 8000 <= rate <= 192000 or not isinstance(attempts, list):
        raise ValueError("Invalid sample rate or attempts")
    groups = {mode: [] for mode in MODES}
    previous_end = -1
    for attempt in attempts:
        if not isinstance(attempt, dict) or set(attempt) != {
            "mode",
            "speech_end_sample",
            "first_audio_sample",
        }:
            raise ValueError("Invalid attempt fields")
        mode = attempt["mode"]
        end = attempt["speech_end_sample"]
        first = attempt["first_audio_sample"]
        if (
            mode not in MODES
            or type(end) is not int
            or end <= previous_end
            or (first is not None and (type(first) is not int or first < end))
        ):
            raise ValueError("Invalid or overlapping sample markers")
        previous_end = end if first is None else first
        groups[mode].append(None if first is None else first - end)
    result = {}
    for mode, samples in groups.items():
        valid = sorted(s for s in samples if s is not None)
        missing = len(samples) - len(valid)
        over = sum(s * 1000 > rate * TARGET_MS for s in valid)
        result[mode] = {
            "attempts": len(samples),
            "missing_audio": missing,
            "over_target": over,
            "p95_ms": round(valid[math.ceil(len(valid) * 0.95) - 1] * 1000 / rate, 3)
            if valid
            else None,
            "max_ms": round(valid[-1] * 1000 / rate, 3) if valid else None,
            "passed": len(samples) >= MIN_PER_MODE and not missing and not over,
        }
    return {
        "scope": "submitted_acoustic_markers_only_not_physical_acceptance",
        "target_ms": TARGET_MS,
        "minimum_attempts_per_mode": MIN_PER_MODE,
        "modes": result,
        "submitted_latency_passed": all(item["passed"] for item in result.values()),
    }


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("input", type=Path)
    parser.add_argument("--output", type=Path, required=True)
    args = parser.parse_args()
    try:
        report = evaluate(json.loads(args.input.read_text(encoding="utf-8")))
        with args.output.open("x", encoding="utf-8") as output:
            json.dump(report, output, indent=2)
            output.write("\n")
    except (OSError, ValueError, TypeError, OverflowError):
        parser.exit(2, "Invalid latency evidence or output unavailable\n")
    print("Submitted markers only; not proof of physical acceptance.")
    return 0 if report["submitted_latency_passed"] else 1


if __name__ == "__main__":
    raise SystemExit(main())
