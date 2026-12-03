"""Independently transcribe encoded AAC using the existing offline Korean Zipformer."""

import hashlib
import json
import os
import subprocess
import sys
from pathlib import Path

import numpy as np
import sherpa_onnx
from paths import HERE, WORK, repository

ROOT = repository()
sys.path.insert(0, str(ROOT / "scripts"))
from align_cast_speech import hangul

MODEL = Path(os.environ["CAST_QA_ASR_MODEL"]).resolve()


def levenshtein(a, b):
    row = list(range(len(b) + 1))
    for i, c in enumerate(a):
        new = [i + 1]
        for j, y in enumerate(b):
            new.append(min(row[j + 1] + 1, new[j] + 1, row[j] + (c != y)))
        row = new
    return row[-1]


def main():
    output = HERE / "korean-asr.json"
    rows = json.loads(output.read_text()) if output.exists() else {}
    records = json.loads((ROOT / "docs/design/cast-voice-verification.json").read_text())["samples"]
    asr = sherpa_onnx.OfflineRecognizer.from_transducer(
        encoder=str(MODEL / "encoder-epoch-99-avg-1.int8.onnx"),
        decoder=str(MODEL / "decoder-epoch-99-avg-1.int8.onnx"),
        joiner=str(MODEL / "joiner-epoch-99-avg-1.int8.onnx"),
        tokens=str(MODEL / "tokens.txt"),
        num_threads=1,
    )
    for d in records:
        a, act = d["id"].split("-")
        p = WORK / "video" / a / (act + ".mp4")
        if not p.exists():
            continue
        sha = hashlib.sha256(p.read_bytes()).hexdigest()
        if rows.get(d["id"], {}).get("encoded_sha256") == sha:
            continue
        audio = np.frombuffer(
            subprocess.check_output(
                [
                    "ffmpeg",
                    "-nostdin",
                    "-v",
                    "error",
                    "-i",
                    str(p),
                    "-map",
                    "0:a:0",
                    "-ac",
                    "1",
                    "-ar",
                    "16000",
                    "-f",
                    "f32le",
                    "-",
                ]
            ),
            dtype="<f4",
        )
        st = asr.create_stream()
        st.accept_waveform(16000, audio)
        asr.decode_stream(st)
        heard = st.result.text
        wanted = hangul(d["reference"])
        norm = hangul(heard)
        rows[d["id"]] = {
            "encoded_sha256": sha,
            "reference": d["reference"],
            "asr_text": heard,
            "hangul_error_rate": round(levenshtein(wanted, norm) / max(1, len(wanted)), 4),
            "known_audio_reference_sha256": d["mp3_sha256"],
            "tokens": st.result.tokens,
            "token_start_s": list(st.result.timestamps),
        }
        output.write_text(json.dumps(rows, indent=2, ensure_ascii=False) + "\n")
        print(d["id"], heard, rows[d["id"]]["hangul_error_rate"], flush=True)


if __name__ == "__main__":
    main()
