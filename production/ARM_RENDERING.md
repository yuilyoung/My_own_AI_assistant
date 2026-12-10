# Rendering the photographed wave and point performances

Each H.264 stream contains one independently rendered RGB frame per 1/60 second at 384×640. A performance starts and ends at the registered neutral photograph. Each actor has individual reach, anticipation, lingering and release times. The eyes acquire the target, followed by head turn and a small transfer of weight. The elbow rises ahead of the wrist. A wave rebounds with a smaller second sweep, and the pointing hand settles slightly after extending its index. The elbow drops along a lower arc while returning. The upper arm, forearm, wrist and individual finger joints follow separate curves. The upper-arm and forearm lengths stay fixed in three dimensions. The projected lengths can vary modestly when the forearm moves toward the camera. Precomputed camera blocking lets the elbow adjust about 167 ms before an approaching fingertip would meet the frame edge. Shape-preserving cubic curves carry phalanx angles and lengths continuously through measured poses. Each shutter samples its own resulting geometry.

The renderer uses the same subject's neutral, mid-gesture and final photographs. When quarter and upper poses are available in the source set, it uses those views as well. MobileSAM segments the neutral sleeve and the photographed hands. MediaPipe measures arm, face and 21 hand landmarks. The wrist crosses under the cuff and the camera sees one continuous hand surface. A projected finger can cover a neighboring finger as the wrist turns. The dedicated hand surface samples the original studio RGB at observed locations to retain fingernails and highlights. Occluded finger surfaces use adjacent skin from the corresponding hand photograph. These are authored photographic performances. The flexions, timing, gaze and camera path use a rig. The method has a frontal camera and cannot synthesize an arbitrary new rear or side view.

## Inputs

The project root supplied to the commands below holds these directories.

- `refs/<actor>/` contains `body-front.png`, `mid-wave.png`, `wave.png`, `mid-point.png` and `point.png`. Optional `quarter-wave.png`, `upper-wave.png`, `quarter-point.png` and `upper-point.png` supply additional measured wrist views.
- `registration/<actor>/*.npz` holds the full image, clean stage, body matte and landmarks from `detect.py`.
- `arm-sources/<actor>/` holds `arm-matte.png` plus one `*-hand.json` and `*-hand-matte.png` per measured pose. The new cardigan and blazer also include `sleeve-seam.json`. Its body-front source checksum and hand-traced 384×640 inner sleeve coordinates disambiguate adjacent fabric in the same color. These saved masks and landmarks permit rendering without installing MobileSAM. `arm-overlay.jpg` is an inspection image.

## Reproduce a take

Use Python 3.12.14, NumPy 1.26.4, SciPy 1.17.1, opencv-contrib-python 4.11.0.86, MediaPipe 0.10.21 and FFmpeg 7.1.5 with libx264. Run from the source bundle's `production` directory. Set MODEL_ROOT to the directory containing the archived photographs and measurement inputs.

```bash
export OPENBLAS_NUM_THREADS=1
python detect.py "$MODEL_ROOT" doyun
python arm_motion.py "$MODEL_ROOT" doyun wave point
python verify_arm_motion.py "$MODEL_ROOT" doyun
```

The outputs are `video/doyun/wave.mp4` and `video/doyun/point.mp4`. Each matching `arm-evidence/doyun/*.json` records the media SHA-256, source photographs and mattes, frame count, camera size, frame rate, the per-frame shoulder–elbow–wrist chain, gaze, skull and thorax roll, wrist angle, finger opening and the 21 projected hand landmarks. The verifier decodes every frame, measures the cuff-to-palm seam against the studio background, and checks visible hand motion in both even and odd moving intervals. It also checks acceleration at the camera margin, bone length, complete timestamps and both neutral joins. The streams have no audio. Native H.264 bytes may differ with FFmpeg, x264, BLAS or operating system versions.

## Decoded release measurements

The twelve native 60 Hz files contain 2,412 pictures. The verifier observed 1,742 intervals with at least 0.5 pixels of hand-joint movement. Each of these intervals changed at least 139 decoded pixels in the hand region by more than six levels in one channel. The worst projected wrist acceleration was 0.777 pixels per frame squared. The smallest horizontal fingertip margin was 16.6 pixels. The centerline from the sleeve through the wrist and palm retained foreground contrast in every frame. The app verifier measured at most 1.6% matching neutral-palm pixels under the raised arm. Pixel measurements use the 384×640 stage.

The comparison samples Isol’s wave and Seorin’s point on the same camera at times common to both streams. [Decoded comparison](../verification/decoded/release/arm-time-comparison.webp) · [Per-take measurements](../verification/decoded/release/native-60-arm-checks.json)

## Regenerate the masks and hand measurements

MobileSAM's TinyViT checkpoint is the official `weights/mobile_sam.pt` from commit `f706ad9c4eb7f219c00d9050e46328518ffb65d2` of ChaoningZhang/MobileSAM. Its SHA-256 is `6dbb90523a35330fedd7f1d3dfc66f995213d81b29a5ca8108dbcdd4e37d6c2f`. The upstream repository includes the Apache License, Version 2.0. The source bundle distributes the resulting actor masks and landmarks. [MobileSAM source and checkpoint](https://github.com/ChaoningZhang/MobileSAM/tree/f706ad9c4eb7f219c00d9050e46328518ffb65d2) · [Upstream license](https://github.com/ChaoningZhang/MobileSAM/blob/f706ad9c4eb7f219c00d9050e46328518ffb65d2/LICENSE)

Set SAM_PYTHON to a separate Python executable with PyTorch 2.8.0+cpu, torchvision 0.23.0+cpu, timm 0.9.16, NumPy and opencv-python-headless 4.11.0.86. Set MOBILE_SAM to the pinned upstream checkout containing its `mobile_sam` package and the verified checkpoint.

```bash
python detect.py "$MODEL_ROOT" doyun
python measure_hands.py "$MODEL_ROOT" doyun
export PYTHONPATH="$MOBILE_SAM"
"$SAM_PYTHON" prepare_arm_mattes.py "$MODEL_ROOT" "$MOBILE_SAM/weights/mobile_sam.pt" doyun
"$SAM_PYTHON" prepare_hand_mattes.py "$MODEL_ROOT" "$MOBILE_SAM/weights/mobile_sam.pt" doyun
python arm_motion.py "$MODEL_ROOT" doyun wave point
python verify_arm_motion.py "$MODEL_ROOT" doyun
```

Repeat with hana, isol, seorin, jihu and hyeonu for the remaining actors. Keep the sleeve neutral matte, intermediate hand mattes, photograph SHA-256 values and joint records together when changing wardrobe or reshooting a subject. The QA directory in the source bundle contains the decoded-video comparisons used to inspect wrist closure, held-pose neutral hand removal, fingertip clearance and gaze onset.
