import pytest

from scripts.check_voice_latency import evaluate


def evidence():
    return {
        "sample_rate_hz": 48000,
        "attempts": [
            {
                "mode": mode,
                "speech_end_sample": i * 96000,
                "first_audio_sample": i * 96000 + 48000,
            }
            for i, mode in enumerate(["assistant"] * 10 + ["companion"] * 10)
        ],
    }


def test_exact_target_passes_for_both_modes():
    result = evaluate(evidence())
    assert result["submitted_latency_passed"] is True
    assert result["modes"]["assistant"]["p95_ms"] == 1000


@pytest.mark.parametrize("first", [None, 48001])
def test_missing_audio_or_one_sample_over_target_fails(first):
    data = evidence()
    data["attempts"][0]["first_audio_sample"] = first
    assert evaluate(data)["submitted_latency_passed"] is False


def test_missing_mode_or_insufficient_attempts_fail():
    data = evidence()
    data["attempts"] = data["attempts"][:10]
    assert evaluate(data)["submitted_latency_passed"] is False
    data["attempts"] = []
    assert evaluate(data)["submitted_latency_passed"] is False


@pytest.mark.parametrize(
    "changes",
    [
        {"speech_end_sample": -1},
        {"first_audio_sample": -1},
        {"speech_end_sample": True},
        {"mode": "demo"},
        {"transcript": "not allowed"},
    ],
)
def test_invalid_or_private_fields_rejected(changes):
    data = evidence()
    data["attempts"][0].update(changes)
    with pytest.raises(ValueError):
        evaluate(data)


def test_overlapping_attempts_rejected():
    data = evidence()
    data["attempts"][1]["speech_end_sample"] = 48000
    with pytest.raises(ValueError):
        evaluate(data)
