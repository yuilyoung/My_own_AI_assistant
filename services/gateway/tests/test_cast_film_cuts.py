from fractions import Fraction

import numpy as np
import pytest

from scripts import verify_cast_films as films


def test_cut_measurement_distinguishes_a_displaced_cuff_from_codec_noise():
    neutral = np.full((192, 128), 164, dtype=np.uint8)
    neutral[52:105, 62:75] = 42
    compressed = neutral.copy()
    compressed[1::2, 1::2] -= 2
    assert films.neutral_cut_delta(compressed, neutral) <= 2
    changed_pose = np.roll(neutral, 10, axis=1)
    assert films.neutral_cut_delta(changed_pose, neutral) > films.MAX_NEUTRAL_CUT_DELTA


def test_hand_framing_catches_a_fingertip_that_leaves_the_locked_shot(monkeypatch, tmp_path):
    edges = np.full((3, 640, 2, 3), 140, dtype=np.uint8)
    monkeypatch.setattr(films, "command", lambda *args: edges.tobytes())
    path = tmp_path / "point.mp4"
    edges[1, 200, 0, 0] = 192
    assert films.check_hand_framing(path, 640) == 3
    edges[1, 201, 0, 0] = 192
    with pytest.raises(ValueError, match=r"frames \[1\]"):
        films.check_hand_framing(path, 640)


def test_raised_arm_clears_the_original_palm(monkeypatch, tmp_path):
    patches = np.full((75, 44, 36, 3), 155, dtype=np.uint8)
    patches[:, 6:33, 7:20] = [193, 151, 138]
    monkeypatch.setattr(films, "command", lambda *args: patches.tobytes())
    path = tmp_path / "doyun" / "wave.mp4"
    with pytest.raises(ValueError, match="resting hand remains"):
        films.resting_hand_residue(path)
    patches[25:45, 6:33, 7:20] = 155
    assert films.resting_hand_residue(path) == 0


@pytest.mark.parametrize(
    ("field", "value"),
    [("fps", 15), ("frames", [[1, 0, 0]]), ("frames", [[1, 0, 0, 1, np.nan, 0]])],
)
def test_live_mouth_track_uses_the_video_clock_and_finite_affine_transforms(field, value):
    clip = {"sha256": "current", "fps": "60", "frames": 1}
    track = {"sha256": "current", "fps": 60, "frames": [[1, 0, 0, 1, 0, 0]]}
    films.check_live_track(track, clip)
    with pytest.raises(ValueError, match="coordinates or timing"):
        films.check_live_track({**track, field: value}, clip)


def test_presentation_times_follow_each_sixtieth_from_the_first_picture():
    # Containers may use a millisecond timescale that cannot represent 1/60 exactly.
    stamps = [round(i * 1000 / 60) for i in range(120)]
    films.check_presentations(stamps, Fraction(1, 1000))
    for broken in ([x + 3 for x in stamps], stamps[:10] + stamps[11:], stamps[::2]):
        with pytest.raises(ValueError, match="presentation times"):
            films.check_presentations(broken, Fraction(1, 1000))


def moving_take():
    picture = np.full((48, 96), 160, dtype=np.uint8)
    picture[6:42, ::8] = 80
    frames = [np.roll(picture, i, axis=1) for i in range(180)]
    return np.stack(frames)


def test_active_cadence_measures_both_halves_of_motion_and_permits_held_poses():
    frames = moving_take()
    frames[32:65] = frames[32]
    assert min(films.check_intermediates(frames)) > 0.95


@pytest.mark.parametrize("section", [slice(None), slice(60, 100)])
def test_cadence_rejects_duplicated_inbetweens_even_when_every_frame_has_codec_noise(section):
    frames = moving_take()
    segment = frames[section]
    segment[1::2] = segment[::2] + 1
    assert np.all(np.any(frames[1:] != frames[:-1], axis=(1, 2)))
    with pytest.raises(ValueError, match="intermediate frames"):
        films.check_intermediates(frames)


def test_single_frame_body_jump_is_detected_during_an_otherwise_moving_take():
    frames = moving_take()
    frames[68, 18:38, 40:65] = 10
    with pytest.raises(ValueError, match="discontinuity at frame 68"):
        films.check_intermediates(frames)


def test_cadence_rejects_alternating_cross_dissolves_of_two_distinct_outlines():
    frames = moving_take()
    endpoints = frames[::2].astype(np.int16)
    frames[1:-1:2] = (endpoints[:-1] + endpoints[1:]) // 2
    with pytest.raises(ValueError, match="linear blends"):
        films.check_intermediates(frames)


def test_speech_offset_is_checked_against_a_single_video_frame(monkeypatch, tmp_path):
    original = np.random.default_rng(4).normal(size=6500).astype(np.float32)
    film = tmp_path / "speech.mp4"
    recording = tmp_path / "korean.mp3"
    duration = Fraction(len(original), 4000)
    for delay in (0, 80):
        shifted = np.concatenate([np.zeros(delay, dtype=np.float32), original])[: len(original)]
        monkeypatch.setattr(films, "pcm", lambda path: original if path == recording else shifted)
        if delay:
            with pytest.raises(ValueError, match="waveform mismatch or offset"):
                films.check_speech(film, recording, duration)
        else:
            assert films.check_speech(film, recording, duration)["offset_ms"] == 0
            with pytest.raises(ValueError, match="Audio duration differs"):
                films.check_speech(film, recording, duration - Fraction(2, 60))


def test_return_indices_reference_the_encoded_clock_and_keep_the_time_budget():
    clip = {"sha256": "current", "fps": "60", "frames": 60}
    track = {
        "sha256": "current",
        "fps": 60,
        "end": 59,
        "match": [10] + [-1] * 59,
        "stop": [54] + [-1] * 59,
    }
    films.check_return_track(track, clip)
    for invalid in (
        {"fps": 30},
        {"stop": [55] + [-1] * 59},
        {"stop": [54.5] + [-1] * 59},
        {"match": [-1] * 60, "stop": [-1] * 60},
        {"sha256": "stale"},
    ):
        with pytest.raises(ValueError, match="return poses"):
            films.check_return_track({**track, **invalid}, clip)
