# Rendering the photographed wave and point performances

Each H.264 stream contains an individually projected pose at every 1/60 second on the fixed 384×640 camera. The shoulder loads, the elbow lifts, the forearm turns toward the camera, and the wrist presents the palm. During a wave the second sweep is smaller. During a point the index extends after the supporting fingers close. The eyes and head lead the hand. Each actor has a separate reach, linger and release time.

The registration photographs revealed a large depth change halfway through the lift. Isol’s forearm projected to approximately 33 pixels at mid-wave, compared with 85 pixels in the resting view. The previous take kept nearly its full projected length and moved the wrist toward the left edge. The renderer now fits shoulder, elbow and wrist directions to the observed camera poses. The central palm turns in three dimensions. Its fixed-length fingers flex along separate curves. A depth buffer resolves which photographed finger covers another. Observed silhouettes and the modeled thickness of a rotating palm determine the outside edge. In a full-body 384-pixel-wide frame, adjacent fingers partly merge when seen edge-on.

The cloth under the arm changes as the elbow turns. The renderer reads folds from the actor’s segmented sleeve in other poses, registered to the same moving bone and silhouette. A twice-resolution filtered photograph supplies the skin, cloth and hair samples. The clean wall and floor stay locked to the camera. During fast movements the camera integrates short sub-frame exposures at the moving skeleton. Its three time samples belong to a single 60 Hz frame. The original photograph supplies each neutral join.

These authored performances use frontal source photographs, estimated relative depth and an orthographic camera. The available view and visible surfaces are limited to those recorded in the photographs.

## Inputs

The project root supplied to the commands below holds these directories.

- `refs/<actor>/` contains `body-front.png`, `mid-wave.png`, `wave.png`, `mid-point.png` and `point.png`. Optional `quarter-wave.png`, `upper-wave.png`, `quarter-point.png` and `upper-point.png` supply additional measured wrist views.
- `registration/<actor>/*.npz` holds the full image, clean stage, body matte and landmarks from `detect.py`.
- Within this checkout, `production/arm-plates/<actor>/` contains the archived sleeve masks and wrist-relative depths of 21 hand landmarks. There are 36 raised-sleeve masks and 42 measured hand-depth files across the cast.
- `arm-sources/<actor>/` holds `arm-matte.png` plus one `*-hand.json` and `*-hand-matte.png` per measured pose. The new cardigan and blazer also include `sleeve-seam.json`. Its body-front source checksum and hand-traced 384×640 inner sleeve coordinates disambiguate adjacent fabric in the same color. These saved masks and landmarks permit rendering without installing MobileSAM. `arm-overlay.jpg` is an inspection image.

## Reproduce a take

Use Python 3.12.14, NumPy 1.26.4, SciPy 1.17.1, opencv-contrib-python 4.11.0.86, MediaPipe 0.10.21 and FFmpeg 7.1.5 with libx264. Run from the source bundle's `production` directory. Set MODEL_ROOT to the directory containing the archived photographs and measurement inputs.

```bash
export OPENBLAS_NUM_THREADS=1
python detect.py "$MODEL_ROOT" doyun
python arm_motion.py "$MODEL_ROOT" doyun wave point
python verify_arm_motion.py "$MODEL_ROOT" doyun
```

The outputs are `video/doyun/wave.mp4` and `video/doyun/point.mp4`. Each matching `arm-evidence/doyun/*.json` records the media SHA-256, source photographs and mattes, frame count, camera size, frame rate, the per-frame shoulder–elbow–wrist chain, gaze, skull and thorax roll, wrist angle, finger opening and the 21 projected hand landmarks with depth relative to the wrist. The verifier decodes every frame, measures the cuff-to-palm seam against the studio background, and checks visible hand motion in both even and odd moving intervals. It also checks acceleration at the camera margin, bone length, complete timestamps and both neutral joins. The streams have no audio. Native H.264 bytes may differ with FFmpeg, x264, BLAS or operating system versions.

## Decoded release measurements

The comparison presents the lift at matched times and in the same camera crop. The per-take checks recompute source and media digests, decode every native frame, measure the cuff-to-palm connection, count changed hand pixels on even and odd intervals, and recover all 20 hand bone lengths from each frame’s recorded coordinates. [Matched lift frames](../verification/motion-repair/hand-turn.webp) · [Native hand checks](../verification/motion-repair/hand-joints.json)

Across the twelve takes, all 2,412 native frames decoded. The verifier found 1,651 moving hand intervals and a minimum horizontal joint margin of 34.9 pixels. Wrist acceleration peaked at 0.57 pixels per frame squared. The maximum difference in reconstructed hand bone length across a clip was 0.0023 pixels after rounding the stored coordinates. Every sampled cuff-to-palm centreline retained foreground coverage.

The independent motion-compensated test tracks the hand and cuff in three adjacent decoded frames. Across twelve takes, the median of the per-take high-frequency residuals fell from 7.00 to 3.91 luma levels. Median local detail changed from 10.95 to 10.15. The version, region and percentile definitions are documented with the [measurement script](../verification/motion-repair/texture.py).

## Regenerate the masks and hand measurements

MobileSAM's TinyViT checkpoint is the official `weights/mobile_sam.pt` from commit `f706ad9c4eb7f219c00d9050e46328518ffb65d2` of ChaoningZhang/MobileSAM. Its SHA-256 is `6dbb90523a35330fedd7f1d3dfc66f995213d81b29a5ca8108dbcdd4e37d6c2f`. The upstream repository includes the Apache License, Version 2.0. The source bundle distributes the resulting actor masks and landmarks. [MobileSAM source and checkpoint](https://github.com/ChaoningZhang/MobileSAM/tree/f706ad9c4eb7f219c00d9050e46328518ffb65d2) · [Upstream license](https://github.com/ChaoningZhang/MobileSAM/blob/f706ad9c4eb7f219c00d9050e46328518ffb65d2/LICENSE)

Set SAM_PYTHON to a separate Python executable with PyTorch 2.8.0+cpu, torchvision 0.23.0+cpu, timm 0.9.16, NumPy and opencv-python-headless 4.11.0.86. Set MOBILE_SAM to the pinned upstream checkout containing its `mobile_sam` package and the verified checkpoint.

```bash
python detect.py "$MODEL_ROOT" doyun
python measure_hands.py "$MODEL_ROOT" doyun
python measure_hands.py "$MODEL_ROOT" doyun --depth-only
export PYTHONPATH="$MOBILE_SAM"
"$SAM_PYTHON" prepare_arm_mattes.py "$MODEL_ROOT" "$MOBILE_SAM/weights/mobile_sam.pt" doyun
"$SAM_PYTHON" prepare_hand_mattes.py "$MODEL_ROOT" "$MOBILE_SAM/weights/mobile_sam.pt" doyun
"$SAM_PYTHON" measure_sleeve_plates.py "$MODEL_ROOT" "$MOBILE_SAM/weights/mobile_sam.pt" doyun
python arm_motion.py "$MODEL_ROOT" doyun wave point
python verify_arm_motion.py "$MODEL_ROOT" doyun
```

Repeat with hana, isol, seorin, jihu and hyeonu for the remaining actors. Keep the sleeve neutral matte, intermediate hand mattes, photograph SHA-256 values and joint records together when changing wardrobe or reshooting a subject. The QA directory in the source bundle contains the decoded-video comparisons used to inspect wrist closure, held-pose neutral hand removal, fingertip clearance and gaze onset.
