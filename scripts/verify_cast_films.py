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


def check_speech(path, reference):
    film, original = pcm(path), pcm(reference)
    if abs(len(film) - len(original)) > 400:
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
    if scores[peak] < 0.93 or abs(peak - search) > 200:
        raise ValueError(
            f"Korean waveform mismatch or offset: {reference.name} ({scores[peak]:.3f})"
        )
    return {"waveform_correlation": round(scores[peak], 4), "offset_ms": (peak - search) / 4}


def verify(path, recording):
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
        or fps < 30
    ):
        raise ValueError(
            f"Expected a portrait H.264/4:2:0 film at 30fps or higher: {width}×{height} {fps}"
        )
    frames = probe(
        path,
        "-select_streams",
        "v:0",
        "-show_frames",
        "-show_entries",
        "frame=best_effort_timestamp_time",
    )["frames"]
    stamps = [float(f["best_effort_timestamp_time"]) for f in frames]
    if len(stamps) < 30 or any(abs((b - a) * fps - 1) > 0.02 for a, b in zip(stamps, stamps[1:])):
        raise ValueError("Missing video frames or irregular presentation times")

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
    }
    if recording:
        if audio[0]["codec_name"] != "aac":
            raise ValueError("Expected AAC Korean sample")
        if abs(float(video["duration"]) - float(audio[0]["duration"])) > 0.12:
            raise ValueError("Audio and picture end at different times")
        result.update(check_speech(path, recording))
    return result


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--actor", choices=ACTORS, action="append")
    parser.add_argument("--json", type=Path)
    args = parser.parse_args()
    tracks = json.loads((WEB / "cast-live/tracks.json").read_text())
    results = {}
    for actor in args.actor or ACTORS:
        directory = WEB / "cast-video" / actor
        for name in (*SPEECH, *SILENT):
            path = directory / f"{name}.mp4"
            recording = None
            if name in SPEECH:
                (recording,) = WEB.glob(f"audio*/{actor}-{name}.mp3")
            try:
                clip = verify(path, recording)
                if name in ("idle", "nod", "tilt"):
                    track = tracks[actor][name]
                    if track["sha256"] != clip["sha256"] or len(track["frames"]) != clip["frames"]:
                        raise ValueError("Live mouth coordinates belong to a different film")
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
