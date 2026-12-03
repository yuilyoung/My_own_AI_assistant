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
    clip = {"sha256": "current", "fps": "30", "frames": 1}
    track = {"sha256": "current", "fps": 30, "frames": [[1, 0, 0, 1, 0, 0]]}
    films.check_live_track(track, clip)
    with pytest.raises(ValueError, match="coordinates or timing"):
        films.check_live_track({**track, field: value}, clip)
