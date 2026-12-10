# Photograph motion and texture review

Install the production Python dependencies and restore the six registered neutral photographs. The Python environment used for the browser check additionally needs the application's development and Playwright dependencies. All image calculations work on decoded local movie pixels. The two user-supplied reference films are not required for reproducing the measurements or reel.

```bash
python verification/motion-repair/texture.py "$APP/apps/web/src/cast-video" "$WORK/registration" texture.json --arm-evidence "$WORK/arm-evidence"
python verification/motion-repair/bow_contacts.py "$APP/apps/web/src/cast-video" "$WORK/registration" bow.json
python verification/motion-repair/browser.py "$APP" "$APP/apps/web/dist" browser.json --chromium /usr/bin/chromium
python verification/motion-repair/reel.py "$OLD/apps/web/src/cast-video" "$APP/apps/web/src/cast-video" "$OLDWORK/arm-evidence" "$WORK/arm-evidence" "$WORK/registration" comparison.mp4
```

For every 384×640 movie, the texture test selects three **consecutive** frames every four native frames. DIS estimates motion from the centre to each neighbouring frame on a padded native-resolution window. An actor's registered face and torso locate the two windows, and the current hair silhouette follows head displacement. In hand gestures, the finger tips, palm and end of the cuff define a third region. A foreground mask excludes the plain backdrop. The reported 8-bit residual is the absolute difference between centre-frame spatial detail and the average of the two motion-compensated neighbours. Spatial detail is luma minus its Gaussian low-pass at σ=1.25 px. Summaries report the 90th percentile of the per-triplet 95th-percentile pixel residual. Motion, edges appearing at occlusions, and flow-estimation errors can also contribute. Inspect the detail amplitude and speed separately and open the paired footage before interpreting reductions.

The bow check tracks visible clothing and shoe corners forward and backward every three frames. It reports the shirt/waist movement and shoe registration when the top of the head first reaches its deepest visible descent. Features with a return error above 0.70 px are discarded; an area with fewer than six remaining corners has no measurement. These are screen displacements in pixels. Front-camera clothes do not measure physical bone lengths.

The browser harness navigates the actual anonymous studio, selects all six cards and all nine corresponding movie tracks per viewport. Each decoded video URL must match the expected shipped MP4 hash, native dimensions, frame advancement and audio state. It checks that the previous actor's sound/video element was retired across all twelve actor changes. The Pixel 7 profile is desktop Chromium emulation.

The side-by-side reel uses the same actor, clock and coordinates for both versions. Full-body views retain their original aspect ratio. Fixed face/garment close-ups share the same crop. For hand actions both panels use the same moving crop centred between the old and new hand positions. Presentation is real-time at 60 fps and the reference uploads are not included in the reel.

For the neutral endpoints the texture script also records raw RGB channel differences between the first two and last two decoded native frames in the registered face rectangle. These numbers catch a one-frame change of sharpness when the renderer leaves or re-enters its reference pose. A real facial movement at either endpoint will contribute to the result.

To join the measurements for a delivered release, run the preceding commands for both immutable versions and pass the six JSON outputs to the comparison script. It refuses to summarize a run if the movie SHA played in either browser profile differs from the decoded texture input.

```bash
python verification/motion-repair/report.py old-texture.json new-texture.json old-bow.json new-bow.json old-browser.json new-browser.json comparison.json
```

Pass `--stills old-stills` or `--stills new-stills` to each browser run to capture each character's actual stage at 0.10 and 1.10 seconds. Use `python verification/motion-repair/browser_sheet.py old-stills new-stills browser-bows.webp` for the six-character 1.10-second comparison. Each pair comes from the same viewport and route.

[The six final decoded bows](decoded-six-bows.webp) show the same 0/28/40/55/90/128 screen frames across all six actors. Each crop retains the camera from the shipped full-body movie.

## Painted portraits

`painted.py` opens the anonymous studio, selects each real 2D card, advances the application’s RAF clock in 1/60-second steps and evaluates native CSS transition keyframes at the same sample time. It measures the composited joint placements at each step and captures the step before advancing again. Pass `--bow-sequence` to save all 157 PNGs per actor per version for the real-time reel. The two panels contain their native 576×576 pixels. The three actor segments each last 157/60 seconds.

```bash
python verification/motion-repair/painted.py "$APP" "$OLD/apps/web/dist" "$APP/apps/web/dist" "$WORK/painted" --chromium /usr/bin/chromium --bow-sequence
python verification/motion-repair/painted_pixels.py "$WORK/painted" "$WORK/painted-metrics.json"
python verification/motion-repair/painted_sheet.py "$WORK/painted" "$APP/docs/design/motion-repair-2d.webp"
python verification/motion-repair/painted_reel.py "$WORK/painted" "$APP/docs/design/motion-repair-2d.mp4"
```

The capture uses the application’s Playwright environment. The image and reel tools use NumPy, OpenCV, Pillow, Noto Sans CJK and FFmpeg. The face check follows actual hair, eye and chin texture on the browser screenshots. It rejects individual optical-flow samples if their per-step round-trip error exceeds 0.7 stage units. The shoulder and hip values use registered drawing landmarks, and the seam checks sample the rendered arm and sleeve masks. The photo and painted portrait checks use distinct source material.
Final built-app playback on both viewports is recorded in [guest-playback.json](guest-playback.json), including each film hash, presented frames and decoded audio bytes.

The final segment of the comparison reel revisits Jihu’s bow. `jihu_hair.py` reproduces the fixed-camera close-up at frames 30/34/37/40/44 from three input movies (previous release, intermediate production candidate, delivered release). The labels show each source film's hash prefix. Intermediate production footage with hash `3602eb6c25` appears only in this diagnostic comparison.
