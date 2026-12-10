# Companion listening and dialogue timing

The app baseline for these comparisons is `4a0071d`. The production inputs for that build are in `1eb2141`. This revision resamples idle and dialogue for all six characters. The other 42 films retain their previous SHA-256 digests.

- `reference-angles.json` samples the projected eye-line (roll) and shoulder-line (roll_sh) in two 24 Hz reference takes every three frames. Missing values indicate undetected landmarks. Only compare the landscape close-up after its camera move.
- `measure.py BEFORE_VIDEO_DIR AFTER_VIDEO_DIR REGISTRATION_DIR angles.json` measures the decoded 60 Hz release files against their neutral frames using face and garment texture. Results list the old and new files in order. The peak frame maximizes their absolute angle difference within each file. These are fixed-camera apparent angles.
- `painted.py BEFORE_DIST AFTER_DIST painted.json --images OUT --chromium CHROMIUM` captures native studio poses on a deterministic 60 Hz clock. The stored angles are the studio's head and torso channels in degrees.
- `browser.json` records anonymous playback on two viewport profiles using `verification/motion-repair/browser.py`. The release hashes are in `verification/release-sha256.json` and recorded Korean voice checks are in `verification/motion-repair/korean-samples.json`.
