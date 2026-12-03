"""Extract timestamped Hangul syllables from the 18 bundled Supertonic recordings.

Supply the extracted sherpa-onnx-zipformer-korean-2024-06-24 directory. This
offline authoring step needs sherpa-onnx, NumPy and ffmpeg. Format the
resulting JSON with the web project’s Prettier before checking it in.
"""

import argparse
import hashlib
import json
import subprocess
from difflib import SequenceMatcher
from pathlib import Path

import numpy as np
import sherpa_onnx

ROOT = Path(__file__).resolve().parents[1]


def hangul(text):
    return "".join(c for c in text if "가" <= c <= "힣")


def syllables(recognition, duration_ms, reference):
    # Zipformer timestamps mark token starts on a 40 ms clock. Within a
    # multi-syllable token interpolate only across a plausible speech interval.
    timed = []
    starts = [round(1000 * t) for t in recognition.timestamps]
    for token, start, end in zip(
        recognition.tokens, starts, starts[1:] + [duration_ms], strict=True
    ):
        chars = hangul(token)
        end = min(end, start + 195 * len(chars))
        for i, char in enumerate(chars):
            a = start + (end - start) * i // len(chars)
            b = start + (end - start) * (i + 1) // len(chars)
            if b > a:
                timed.append((char, a, b))
    # Names and inflections can be mistranscribed. Drive from the actual signal
    # wherever we could not match the published Korean script.
    spoken = "".join(c for c, _, _ in timed)
    kept = []
    for a, _, size in SequenceMatcher(
        None, spoken, hangul(reference), autojunk=False
    ).get_matching_blocks():
        kept.extend(timed[a : a + size])
    return {
        "text": "".join(c for c, _, _ in kept),
        "start": [a for _, a, _ in kept],
        "end": [b for _, _, b in kept],
    }


def generate(models):
    recognizer = sherpa_onnx.OfflineRecognizer.from_transducer(
        encoder=str(models / "encoder-epoch-99-avg-1.int8.onnx"),
        decoder=str(models / "decoder-epoch-99-avg-1.int8.onnx"),
        joiner=str(models / "joiner-epoch-99-avg-1.int8.onnx"),
        tokens=str(models / "tokens.txt"),
        num_threads=2,
    )
    records = json.loads((ROOT / "docs/design/cast-voice-verification.json").read_text())["samples"]
    result = {}
    for record in records:
        key = record["id"]
        (clip,) = (ROOT / "apps/web/src").glob(f"audio*/{key}.mp3")
        if hashlib.sha256(clip.read_bytes()).hexdigest() != record["mp3_sha256"]:
            raise ValueError(f"Recording changed; verify its new transcript and checksum: {key}")
        pcm = subprocess.check_output(
            [
                "ffmpeg",
                "-loglevel",
                "error",
                "-i",
                str(clip),
                "-ac",
                "1",
                "-ar",
                "16000",
                "-f",
                "f32le",
                "pipe:1",
            ]
        )
        audio = np.frombuffer(pcm, dtype="<f4")
        stream = recognizer.create_stream()
        stream.accept_waveform(16000, audio)
        recognizer.decode_stream(stream)
        result[key] = syllables(stream.result, round(len(audio) / 16), record["reference"])
    output = ROOT / "apps/web/src/audio3d/korean-syllables.json"
    output.write_text(json.dumps(result, ensure_ascii=False, separators=(",", ":")) + "\n")


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("models", type=Path)
    generate(parser.parse_args().models)
