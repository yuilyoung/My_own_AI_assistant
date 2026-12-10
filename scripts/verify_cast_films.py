"""Check the released portrait films against their decoded frames and original Korean recordings.

Run from any directory with FFmpeg, ffprobe, and the project's development dependencies.
"""

import argparse
import hashlib
import json
import subprocess
from fractions import Fraction
from pathlib import Path

import numpy as np

WEB = Path(__file__).resolve().parents[1] / "apps/web/src"
ACTORS = ("hana", "isol", "seorin", "doyun", "jihu", "hyeonu")
SPEECH = ("greeting", "intro", "dialogue")
SILENT = ("idle", "bow", "wave", "nod", "point", "tilt")
FPS = 60
MAX_NEUTRAL_CUT_DELTA = 6.0
# Resting palm positions in the locked 384×640 studio camera, measured from
# each actor's neutral source. The raised hand must clear this area during a take.
RESTING_PALM = {
    "hana": (101, 345),
    "isol": (78, 345),
    "seorin": (125, 343),
    "doyun": (122, 349),
    "jihu": (150, 342),
    "hyeonu": (143, 342),
}


def command(*args):
    return subprocess.check_output([str(arg) for arg in args])


def probe(path, *options):
    return json.loads(command("ffprobe", "-v", "error", *options, "-of", "json", path))


def pcm(path):
    wave = command(
        "ffmpeg",
        "-nostdin",
        "-v",
        "error",
        "-i",
        path,
        "-map",
        "0:a:0",
        "-ac",
        "1",
        "-ar",
        "4000",
        "-f",
        "f32le",
        "-",
    )
    return np.frombuffer(wave, dtype="<f4")


def check_speech(path, reference, duration):
    film, original = pcm(path), pcm(reference)
    if (
        abs(duration - Fraction(len(original), 4000)) > Fraction(1, FPS)
        or abs(len(film) - len(original)) > 400
    ):
        raise ValueError(f"Audio duration differs from {reference.name}")
    # Allow a codec's fractional frame of padding. Measure the waveforms themselves
    # so swapping otherwise valid Korean recordings is also detected.
    search = 260
    length = min(len(film), len(original)) - 2 * search
    if length <= 0:
        raise ValueError("Truncated audio")
    target = original[search : search + length]
    denominator = np.linalg.norm(target)
    scores = []
    for offset in range(search * 2 + 1):
        clip = film[offset : offset + length]
        norm = denominator * np.linalg.norm(clip)
        scores.append(float(np.dot(clip, target) / norm) if norm else 0)
    peak = int(np.argmax(scores))
    if scores[peak] < 0.93 or abs(peak - search) > 4000 / FPS:
        raise ValueError(
            f"Korean waveform mismatch or offset: {reference.name} ({scores[peak]:.3f})"
        )
    return {"waveform_correlation": round(scores[peak], 4), "offset_ms": (peak - search) / 4}


def neutral_cut_delta(frame, neutral):
    # Evaluate the strongest 5% of changes inside the actor's part of the shot.
    # Averaging the whole studio would hide jumps at a sleeve, face or hem.
    difference = np.abs(frame[:, 20:-20].astype(np.int16) - neutral[:, 20:-20])
    count = max(1, difference.size // 20)
    return float(np.partition(difference.ravel(), -count)[-count:].mean())


def check_presentations(stamps, time_base):
    # Use stream ticks. Even a rounded container timescale must put every
    # frame within half a tick of its intended instant on the 60 Hz timeline.
    if (
        len(stamps) < FPS
        or not 0 < time_base <= Fraction(1, FPS)
        or stamps[0] != 0
        or any(b <= a for a, b in zip(stamps, stamps[1:]))
        or any(
            abs(timestamp * time_base - Fraction(index, FPS)) > time_base / 2
            for index, timestamp in enumerate(stamps)
        )
    ):
        raise ValueError("Missing video frames or irregular presentation times")


def check_intermediates(frames):
    # Measure both adjacent steps on the same moving edges. A repeated frame
    # re-encoded as H.264 usually differs by a few bits from its original.
    # Ignore held poses, for which there is no motion to subdivide.
    body = frames[:, :, 15:-15].astype(np.int16)
    count, height, width = body.shape
    blocks = body[:, : height // 4 * 4, : width // 4 * 4].reshape(
        count, height // 4, 4, width // 4, 4
    )
    broad = blocks.mean(axis=(2, 4), dtype=np.float32)
    progress = np.full(len(body), np.nan)
    blend_residuals = ([], [])
    for index in range(1, len(body) - 1):
        before, middle, after = body[index - 1 : index + 2]
        span = np.abs(after - before)
        first = np.abs(middle - before)
        last = np.abs(after - middle)
        # A large area blinking into a different pose and immediately back
        # is distinct from an ordinary change in gaze or motion direction.
        # Average 4×4 blocks for this test so a narrow seam moving normally
        # across one pixel in the middle image is not counted as a flash.
        a, b, c = broad[index - 1 : index + 2]
        pop = (np.abs(c - a) <= 3) & (np.abs(b - a) >= 24) & (np.abs(b - c) >= 24)
        if pop.mean() > 0.02:
            raise ValueError(f"One-frame pose discontinuity at frame {index}")
        moving = span >= 4
        if moving.sum() >= 25:
            steps = (first[moving].sum(), last[moving].sum())
            progress[index] = min(steps) >= 0.15 * sum(steps)
            residual = np.abs(2 * middle[moving] - before[moving] - after[moving])
            blend_residuals[index % 2].append(residual.sum() / span[moving].sum())

    shares = []
    for parity in (0, 1):
        samples = progress[parity::2]
        measured = samples[np.isfinite(samples)]
        if len(measured) < 4 or measured.mean() < 0.65:
            raise ValueError(f"Insufficient changing intermediate frames (parity {parity})")
        shares.append(round(float(measured.mean()), 3))
    # A linear dissolve inserts two translucent outlines of a moving limb.
    # A smooth real edge can also pass near the arithmetic midpoint. Reject
    # only a persistent alternating pattern where one parity fits the blend
    # closely and the other departs substantially from it.
    low, high = sorted(float(np.median(samples)) for samples in blend_residuals)
    if low < 0.13 and high > 0.3 and high > 4 * low:
        raise ValueError("Alternating frames are linear blends of adjacent poses")
    # Also catch short sections running at half rate in an otherwise valid take.
    window = FPS // 2
    for start in range(0, len(progress) - window + 1, window // 2):
        samples = progress[start : start + window]
        measured = samples[np.isfinite(samples)]
        if len(measured) >= window // 2 and measured.mean() < 1 / 3:
            raise ValueError(f"Repeated intermediate frames around frame {start + window // 2}")
    return shares


def check_hand_framing(path, height):
    # Read the outermost native RGB columns. Scaling the frame for this check
    # loses fingertips touching the border for only a handful of pixels.
    raw = command(
        "ffmpeg",
        "-nostdin",
        "-v",
        "error",
        "-i",
        path,
        "-filter_complex_threads",
        "1",
        "-filter_complex",
        "[0:v]format=rgb24,split=2[left][right];"
        "[left]crop=1:ih:0:0[l];[right]crop=1:ih:iw-1:0[r];[l][r]hstack",
        "-an",
        "-threads",
        "1",
        "-f",
        "rawvideo",
        "-",
    )
    edges = np.frombuffer(raw, dtype=np.uint8).reshape(-1, height, 2, 3).astype(np.int16)
    changed = np.max(np.abs(edges - edges[:1]), axis=-1) > 28
    # Two adjacent changed pixels on the same edge reject a clipped outline
    # while tolerating isolated H.264 ringing in the fixed studio background.
    contact = (changed[:, 1:] & changed[:, :-1]).any(axis=(1, 2))
    clipped = np.flatnonzero(contact)
    if clipped.size:
        raise ValueError(f"Gesture leaves the frame at frames {clipped[:12].tolist()}")
    return len(contact)


def resting_hand_residue(path):
    x, y = RESTING_PALM[path.parent.name]
    raw = command(
        "ffmpeg",
        "-nostdin",
        "-v",
        "error",
        "-i",
        path,
        "-an",
        "-vf",
        f"scale=384:640:flags=area,format=rgb24,crop=36:44:{x - 18}:{y - 22}",
        "-threads",
        "1",
        "-f",
        "rawvideo",
        "-",
    )
    patches = np.frombuffer(raw, dtype=np.uint8).reshape(-1, 44, 36, 3).astype(np.int16)
    red, green, blue = np.moveaxis(patches, -1, 0)
    palm = (red > green + 8) & (red > blue + 13) & (red < 248) & (green > 47)
    if palm[0].sum() < 80:
        raise ValueError("Recheck the resting palm location for this costume")
    # At the hold, count neutral hand pixels that still have the same colour in
    # the same place. This catches a floating hand left behind under a raised arm.
    hold = slice(len(patches) // 3, len(patches) * 3 // 5)
    matches = np.abs(patches[hold] - patches[0]).mean(axis=-1) < 14
    fraction = float(np.median((matches & palm[hold])[:, palm[0]].mean(axis=1)))
    if fraction > 0.15:
        raise ValueError(f"Original resting hand remains visible during gesture ({fraction:.0%})")
    return round(fraction, 3)


def verify(path, recording, neutral):
    info = probe(path, "-show_streams", "-show_format")
    streams = info["streams"]
    videos = [s for s in streams if s["codec_type"] == "video"]
    audio = [s for s in streams if s["codec_type"] == "audio"]
    if len(videos) != 1 or len(audio) != int(recording is not None):
        raise ValueError("Unexpected stream layout")
    video = videos[0]
    fps = Fraction(video["avg_frame_rate"])
    width, height = video["width"], video["height"]
    if (
        video["codec_name"] != "h264"
        or video["pix_fmt"] != "yuv420p"
        or height <= width
        or fps != FPS
    ):
        raise ValueError(
            f"Expected a portrait H.264/4:2:0 film at {FPS}fps: {width}×{height} {fps}"
        )
    frames = probe(
        path,
        "-select_streams",
        "v:0",
        "-show_frames",
        "-show_entries",
        "frame=best_effort_timestamp",
    )["frames"]
    stamps = [int(frame["best_effort_timestamp"]) for frame in frames]
    check_presentations(stamps, Fraction(video["time_base"]))

    raw = command(
        "ffmpeg",
        "-nostdin",
        "-v",
        "error",
        "-i",
        path,
        "-map",
        "0:v:0",
        "-vf",
        "scale=128:192:flags=area,format=gray",
        "-vsync",
        "0",
        "-f",
        "rawvideo",
        "-",
    )
    thumbnails = np.frombuffer(raw, dtype=np.uint8).reshape((-1, 192, 128))
    changes = np.any(thumbnails[1:] != thumbnails[:-1], axis=(1, 2))
    distinct = int(np.count_nonzero(changes)) + 1
    if len(thumbnails) != len(stamps) or distinct < len(stamps) * 0.85:
        raise ValueError(f"Static/duplicated frames: {distinct}/{len(stamps)} changed")
    result = {
        "sha256": hashlib.sha256(path.read_bytes()).hexdigest(),
        "dimensions": [width, height],
        "fps": str(fps),
        "frames": len(stamps),
        "changed_frames": distinct,
        "active_intermediate_fraction_by_parity": check_intermediates(thumbnails),
    }
    if neutral is None:
        neutral = thumbnails[0].copy()
    # The application cuts between idle and an authored take in both directions.
    cuts = [neutral_cut_delta(thumbnails[index], neutral) for index in (0, -1)]
    if max(cuts) > MAX_NEUTRAL_CUT_DELTA:
        raise ValueError(f"Visible jump between idle and the start/end of this take: {cuts}")
    result["neutral_cut_delta_8bit"] = [round(value, 2) for value in cuts]
    if path.stem in ("wave", "point"):
        result["frames_checked_for_hand_clipping"] = check_hand_framing(path, height)
        result["resting_hand_residue"] = resting_hand_residue(path)
    if recording:
        if audio[0]["codec_name"] != "aac":
            raise ValueError("Expected AAC Korean sample")
        if Fraction(audio[0]["start_time"]) != 0:
            raise ValueError("Korean audio does not start on the picture clock")
        # MP4 edit lists can round the declared duration to the nearest millisecond.
        end_delta = abs(Fraction(video["duration"]) - Fraction(audio[0]["duration"]))
        if end_delta > Fraction(1, FPS) + Fraction(1, 1000):
            raise ValueError("Audio and picture end more than a frame apart")
        result["audio_video_end_delta_ms"] = round(float(end_delta) * 1000, 2)
        result.update(check_speech(path, recording, Fraction(audio[0]["duration"])))
    return result, neutral


def check_live_track(track, clip):
    transforms = np.asarray(track["frames"])
    if (
        track["sha256"] != clip["sha256"]
        or track.get("fps") != float(Fraction(clip["fps"]))
        or transforms.shape != (clip["frames"], 6)
        or not np.issubdtype(transforms.dtype, np.number)
        or not np.isfinite(transforms).all()
    ):
        raise ValueError("Live mouth coordinates or timing do not match this film")


def check_return_track(track, clip):
    end, matches, stops = track["end"], track["match"], track["stop"]
    fps = Fraction(clip["fps"])
    if (
        track["sha256"] != clip["sha256"]
        or track.get("fps") != fps
        or len(matches) != clip["frames"]
        or len(stops) != clip["frames"]
        or type(end) is not int
        or not 0 <= end < len(matches)
        or any(
            type(start) is not int
            or type(stop) is not int
            or (
                (start, stop) != (-1, -1)
                and not (
                    i <= start < stop <= end and stop - start <= round(Fraction(95, 100) * fps)
                )
            )
            for i, (start, stop) in enumerate(zip(matches, stops))
        )
        or all(start == -1 for start in matches)
    ):
        raise ValueError("Regenerate the gesture return poses for this film")


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--actor", choices=ACTORS, action="append")
    parser.add_argument("--json", type=Path)
    args = parser.parse_args()
    tracks = json.loads((WEB / "cast-live/tracks.json").read_text())
    returns = json.loads((WEB / "cast-returns.json").read_text())
    results = {}
    for actor in args.actor or ACTORS:
        directory = WEB / "cast-video" / actor
        neutral = None
        for name in (*SILENT, *SPEECH):
            path = directory / f"{name}.mp4"
            recording = None
            if name in SPEECH:
                (recording,) = WEB.glob(f"audio*/{actor}-{name}.mp3")
            try:
                clip, neutral = verify(path, recording, neutral)
                if name in ("idle", "nod", "tilt"):
                    check_live_track(tracks[actor][name], clip)
                if name in SILENT and name != "idle":
                    check_return_track(returns[actor][name], clip)
                results[f"{actor}/{name}"] = clip
            except (ValueError, OSError, subprocess.CalledProcessError) as error:
                raise SystemExit(f"{path}: {error}") from error
        print(
            f"{actor}: {len(SPEECH)} Korean samples and {len(SILENT)} silent clips verified",
            flush=True,
        )
    if args.json:
        args.json.write_text(json.dumps(results, indent=2) + "\n", encoding="utf-8")


if __name__ == "__main__":
    main()
