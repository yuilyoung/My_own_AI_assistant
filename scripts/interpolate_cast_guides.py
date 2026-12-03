"""Run the official RIFE v4.6 CPU model between pairs of 15 Hz photo motion guides."""

import argparse
import hashlib
import json
import os
import shutil
import subprocess
import tempfile
import time
from pathlib import Path

from PIL import Image, ImageChops, ImageStat


def sha256(path):
    with path.open("rb") as source:
        return hashlib.file_digest(source, "sha256").hexdigest()


def rgb(path):
    with Image.open(path) as source:
        return source.convert("RGB")


def run(args, **kwargs):
    result = subprocess.run(args, capture_output=True, text=True, **kwargs)
    if result.returncode:
        raise RuntimeError(f"{args[0]} exited {result.returncode}: {result.stderr.strip()}")
    return result


def version(tool):
    return run([tool, "-version"]).stdout.splitlines()[0]


def render(key_dir, output, manifest, binary, model, threads, temp_root):
    started = time.monotonic()
    guides = sorted(key_dir.glob("*.png"), key=lambda p: int(p.stem))
    if len(guides) < 2 or [int(p.stem) for p in guides] != list(range(0, len(guides) * 2, 2)):
        raise ValueError(f"{key_dir} needs sequential 30 fps frame numbers 0, 2, 4, ...")
    frame_count = 2 * len(guides) - 1
    size = rgb(guides[0]).size
    if any(n % 32 for n in size):
        raise ValueError(f"RIFE CPU v4.6 requires dimensions aligned to 32, received {size}")
    guide_digests = [sha256(path) for path in guides]
    signature = {
        "guides_sha256": hashlib.sha256("".join(guide_digests).encode()).hexdigest(),
        "model_weights_sha256": sha256(model / "flownet.bin"),
        "model_architecture_sha256": sha256(model / "flownet.param"),
        "binary_sha256": sha256(binary),
        "encoder": version("ffmpeg"),
        "encoding": "libx264 CRF 17 preset medium yuv420p",
    }
    if output.is_file() and manifest.is_file():
        prev = json.loads(manifest.read_text())
        if prev.get("inputs") == signature and prev.get("video_sha256") == sha256(output):
            print(f"Current {output}", flush=True)
            return
    output.parent.mkdir(parents=True, exist_ok=True)
    manifest.parent.mkdir(parents=True, exist_ok=True)
    with tempfile.TemporaryDirectory(dir=temp_root) as work:
        tmp = Path(work)
        src, frames = tmp / "input", tmp / "frames"
        src.mkdir()
        frames.mkdir()
        for i, path in enumerate(guides):
            with Image.open(path) as image:
                if image.size != size:
                    raise ValueError(f"Inconsistent dimensions in {path}")
            destination = src / f"{i:07d}.png"
            # Snapshot each regular file. ncnn skips symbolic links, and a concurrent
            # authoring pass can rewrite the original while inference is running.
            shutil.copyfile(path, destination)
            if sha256(destination) != guide_digests[i]:
                raise RuntimeError(f"Guide changed during staging: {path}")
        # ncnn v4 maps every output position i to i*N/target. The final repeated
        # endpoint must be discarded to obtain exactly 2*N-1 frames at 30 Hz.
        env = dict(os.environ, OMP_NUM_THREADS=str(threads))
        run(
            [
                str(binary),
                "-i",
                str(src),
                "-o",
                str(frames),
                "-m",
                str(model),
                "-g",
                "-1",
                "-j",
                f"1:{threads}:1",
                "-n",
                str(frame_count + 1),
            ],
            env=env,
        )
        if len(list(frames.glob("*.png"))) != frame_count + 1:
            raise RuntimeError("RIFE did not produce its requested output sequence")
        # Check each anchor and audit how many intermediate outputs contain
        # genuine changes relative to both anchors. Eyes, fingers and lips may
        # move in a small region, so full-frame thresholds are inappropriate.
        previous = rgb(guides[0])
        unique_midpoints, distinct_from_blend = 0, 0
        mid_deltas = []
        for i, guide in enumerate(guides):
            current = rgb(guide)
            emitted = rgb(frames / f"{2 * i + 1:08d}.png")
            if ImageChops.difference(current, emitted).getbbox():
                raise RuntimeError(f"RIFE drifted from the guide at frame {2 * i}")
            if i:
                middle = rgb(frames / f"{2 * i:08d}.png")
                delta_before = ImageChops.difference(previous, middle)
                delta_after = ImageChops.difference(current, middle)
                if delta_before.getbbox() and delta_after.getbbox():
                    unique_midpoints += 1
                if ImageChops.difference(Image.blend(previous, current, 0.5), middle).getbbox():
                    distinct_from_blend += 1
                mid_deltas.append(sum(ImageStat.Stat(delta_before).mean) / 3)
            previous = current
        # Stage the final file in the destination filesystem for atomic publication.
        with tempfile.NamedTemporaryFile(dir=output.parent, suffix=".mp4", delete=False) as handle:
            video_tmp = Path(handle.name)
        try:
            run(
                [
                    "ffmpeg",
                    "-v",
                    "error",
                    "-nostdin",
                    "-y",
                    "-framerate",
                    "30",
                    "-start_number",
                    "1",
                    "-i",
                    str(frames / "%08d.png"),
                    "-frames:v",
                    str(frame_count),
                    "-an",
                    "-c:v",
                    "libx264",
                    "-threads",
                    "2",
                    "-crf",
                    "17",
                    "-preset",
                    "medium",
                    "-pix_fmt",
                    "yuv420p",
                    "-movflags",
                    "+faststart",
                    str(video_tmp),
                ]
            )
            details = json.loads(
                run(
                    [
                        "ffprobe",
                        "-v",
                        "error",
                        "-select_streams",
                        "v:0",
                        "-show_entries",
                        "stream=nb_frames,width,height,avg_frame_rate",
                        "-of",
                        "json",
                        str(video_tmp),
                    ]
                ).stdout
            )["streams"][0]
            if (
                [details["width"], details["height"]] != list(size)
                or details["avg_frame_rate"] != "30/1"
                or int(details["nb_frames"]) != frame_count
            ):
                raise RuntimeError(f"Unexpected encoded stream: {details}")
            video_sha = sha256(video_tmp)
            video_tmp.replace(output)
        finally:
            video_tmp.unlink(missing_ok=True)
    report = {
        "engine": "RIFE neural frame interpolation v4.6, ncnn CPU 20221029",
        "upstream": "https://github.com/nihui/rife-ncnn-vulkan/releases/tag/20221029",
        "frame_rate": 30,
        "width": size[0],
        "height": size[1],
        "frames": frame_count,
        "input_guides_15fps": len(guides),
        "neural_interpolated_frames": len(guides) - 1,
        "midpoints_pixel_distinct_from_both_guides": unique_midpoints,
        "midpoints_pixel_distinct_from_rgb_crossfade": distinct_from_blend,
        "mean_guide_to_midpoint_rgb_delta_8bit": round(sum(mid_deltas) / len(mid_deltas), 4),
        "inputs": signature,
        "video_sha256": video_sha,
        "render_seconds": round(time.monotonic() - started, 2),
    }
    partial = manifest.with_suffix(".json.part")
    partial.write_text(json.dumps(report, indent=2) + "\n")
    partial.replace(manifest)
    print(
        f"{output} {frame_count} frames, {unique_midpoints}/{len(guides) - 1} distinct midpoints, {report['render_seconds']}s",
        flush=True,
    )


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("key_dir", type=Path)
    parser.add_argument("output", type=Path)
    parser.add_argument("manifest", type=Path)
    parser.add_argument("--binary", type=Path, required=True)
    parser.add_argument("--model", type=Path, required=True)
    parser.add_argument("--threads", type=int, default=4)
    parser.add_argument("--temp-root", type=Path)
    args = parser.parse_args()
    render(
        args.key_dir.resolve(),
        args.output.resolve(),
        args.manifest.resolve(),
        args.binary.resolve(),
        args.model.resolve(),
        args.threads,
        args.temp_root,
    )
