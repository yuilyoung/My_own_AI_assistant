"""Local Korean multi-voice Supertonic 2 worker, using preinstalled CPU models."""

import os
import re
import sys
from pathlib import Path
from typing import Literal, NamedTuple

# Both workers can run directly in their own virtual environment.
sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
from cast_tempo import shape_cast_pauses  # noqa: E402
from tts_http import TextInput, create_worker_app, pcm16_wav  # noqa: E402

PORT = 8767


class VoiceInput(TextInput):
    voice: Literal["hana", "seorin", "isol", "doyun", "jihu", "hyeonu"] = "seorin"


class VoiceProfile(NamedTuple):
    speaker: int
    speech_rate: float  # Native syllable timing, applied by Supertonic.
    question_rate: float
    register: float  # Change resonance and pitch by this ratio after synthesis.
    pause_seconds: float
    exclamation_rate: float | None = None


# The gallery and live turns use the same Korean stock speakers and direction.
VOICE_PROFILES = {
    "hana": VoiceProfile(
        speaker=1,
        speech_rate=1.085,
        question_rate=1.035,
        register=1.0,
        pause_seconds=0.19,
        exclamation_rate=1.11,
    ),
    "seorin": VoiceProfile(
        speaker=0, speech_rate=1.01, question_rate=0.96, register=0.98, pause_seconds=0.36
    ),
    "isol": VoiceProfile(
        speaker=3,
        speech_rate=1.005,
        question_rate=0.97,
        register=1.025,
        pause_seconds=0.24,
        exclamation_rate=1.03,
    ),
    "doyun": VoiceProfile(
        speaker=8,
        speech_rate=1.08,
        question_rate=1.035,
        register=1.025,
        pause_seconds=0.18,
        exclamation_rate=1.105,
    ),
    "jihu": VoiceProfile(
        speaker=5,
        speech_rate=1.035,
        question_rate=0.995,
        register=1.0,
        pause_seconds=0.24,
        exclamation_rate=1.055,
    ),
    "hyeonu": VoiceProfile(
        speaker=9,
        speech_rate=0.985,
        question_rate=0.945,
        register=0.99,
        pause_seconds=0.32,
    ),
}
MODEL_FILES = {
    "duration_predictor": "duration_predictor.int8.onnx",
    "text_encoder": "text_encoder.int8.onnx",
    "vector_estimator": "vector_estimator.int8.onnx",
    "vocoder": "vocoder.int8.onnx",
    "tts_json": "tts.json",
    "unicode_indexer": "unicode_indexer.bin",
    "voice_style": "voice.bin",
}


_SENTENCE_BREAK = re.compile(r"""[.!?…。！？]["'”’」』)）]*\s+\S""")


def _speech_rate(text: str, profile: VoiceProfile) -> float:
    ending = text.rstrip(" \t\r\n\"'”’」』)）")
    if profile.exclamation_rate is not None:
        # An ending mark directs a short utterance. For several sentences, let
        # the model pace each sentence in context at the character's base rate.
        if _SENTENCE_BREAK.search(ending):
            return profile.speech_rate
        if ending.endswith(("!", "！")):
            return profile.exclamation_rate
    return profile.question_rate if ending.endswith(("?", "？")) else profile.speech_rate


def create_app(token, synthesize, *, port=PORT):
    return create_worker_app(
        token, "supertonic-2", port, VoiceInput, lambda body: synthesize(body.text, body.voice)
    )


def load_synthesizer(directory: Path, *, seed: int | None = None):
    paths = {key: str(directory / name) for key, name in MODEL_FILES.items()}
    for path in paths.values():
        if not Path(path).is_file():
            raise ValueError(f"Missing Supertonic 2 model file: {path}")

    import numpy as np
    import sherpa_onnx
    import soxr

    model = sherpa_onnx.OfflineTts(
        sherpa_onnx.OfflineTtsConfig(
            model=sherpa_onnx.OfflineTtsModelConfig(
                supertonic=sherpa_onnx.OfflineTtsSupertonicModelConfig(**paths),
                num_threads=3,
                provider="cpu",
            )
        )
    )
    if model.num_speakers < 5:
        raise ValueError("Expected Supertonic 2 model with F1–F5 speaker styles")

    def synthesize(text, voice):
        config = sherpa_onnx.GenerationConfig()
        profile = VOICE_PROFILES[voice]
        if profile.speaker >= model.num_speakers:
            raise ValueError(f"Installed Supertonic model has no speaker for {voice}")
        config.sid = profile.speaker
        config.speed = _speech_rate(text, profile)
        config.num_steps = 24
        extra = {"lang": "ko", "silence_duration": str(profile.pause_seconds)}
        if seed is not None:
            extra["seed"] = str(seed)
        config.extra = extra
        audio = model.generate(text, config)
        samples = audio.samples
        if profile.register != 1.0:
            samples = soxr.resample(
                np.asarray(samples, dtype=np.float32),
                audio.sample_rate * profile.register,
                audio.sample_rate,
                quality="HQ",
            )
        paced = shape_cast_pauses(samples, audio.sample_rate, profile.pause_seconds)
        peak = np.max(np.abs(paced))
        if peak > 0.9:
            paced = paced * (0.9 / peak)
        return pcm16_wav(paced, audio.sample_rate)

    return synthesize


def main():
    import uvicorn

    token = os.environ.get("SUPERTONIC_TOKEN", "")
    directory = os.environ.get("SUPERTONIC_MODEL_DIR")
    if len(token) < 32 or not directory:
        raise SystemExit("Set SUPERTONIC_TOKEN (32+ characters) and SUPERTONIC_MODEL_DIR.")
    app = create_app(token, load_synthesizer(Path(directory)))
    uvicorn.run(app, host="127.0.0.1", port=PORT, access_log=False)


if __name__ == "__main__":
    main()
