# Native 60 fps review

Use the existing OpenCV/NumPy/Pillow production environment for pixel probes and evidence graphics. Use the application's Playwright/Python environment for the gateway and Chromium probes. Install Noto Sans CJK for the Korean graphics.

- `encoded.py BEFORE AUDIT/before-encoded.json` and `encoded.py AFTER AUDIT/after-encoded.json` decode all 54 films in each cast bank. BEFORE and AFTER point to directories containing actor names and MP4 files.
- `track_idle_faces.py BEFORE AFTER RESTORED/registration AUDIT/decoded-idle-facial-tracking.json` compares the signed movement of face texture at 15 Hz in each idle take, tracking against its own first decoded frame.
- `subframes.py AFTER AUDIT/subframes.json` checks whether a feature moving at least 1.5 source pixels over 1/30 s occupies an intermediate position in the actual odd frame. Its bidirectional consistency and perpendicular tolerance are expressed in source pixels.
- `playback.py --app APP --dist BUILT_SITE --json AUDIT/browser/after/playback.json` plays 18 spoken samples in fresh desktop and Pixel 7 Chromium contexts. For the dedicated second pass, run the same command and write `AUDIT/browser/after/compositor.json`. It measures differences in first and last `presentedFrames` and `expectedDisplayTime`, along with JavaScript callback count and playback-quality frame counters, in the same callback window. The browser entry in the HTML must match the served document. Each character switch pauses the previous player, disconnects it and releases its media source. Set the output to the corresponding before directory to probe a baseline build.
- Copy `../browser/capture.py` to `AUDIT/browser/` and run that copy with `before BASELINE_DIST --app APP` and `after CURRENT_DIST --app APP`. Capture writes each version's actual stage screenshots next to the copied script.
- Run `../speech/analyze.py --out AUDIT/speech AFTER/ACTOR/dialogue.mp4` for each actor with `CAST_QA_REPO` set to the application checkout.
- `reel.py BEFORE AFTER DOCS/cast-60fps-comparison.mp4` produces the synchronized normal-speed comparison. The old movie naturally holds each sample for two frames of the 60 Hz comparison.
- `sheets.py BEFORE AFTER AUDIT/browser DOCS` makes matched browser and close-up image sheets. `summarize.py BEFORE AFTER AUDIT DOCS --before-dist BASELINE_DIST --after-dist CURRENT_DIST` combines the JSON, checking measured SHA-256 digests against the distributed movies.

The summary reports relative timing over six fixed motions. Image and audio measurements describe the sampled clips on this machine. They cannot establish viewer preference, physical device performance or the authenticity of unobserved anatomy.

## Painted 2D bows

Run `python verification/motion60/bow2d.py BASELINE_DIST CURRENT_DIST OUTPUT` with Playwright Chromium installed. For a system browser, append `--chromium /path/to/chromium`. The recorded baseline is the extracted Windows web bundle at app commit `3c81a18`. Each actor's published web stage is sampled at 157 deterministic 60 Hz ticks with a fixed 1190×840 viewport and 2× raster scale. The script saves five matched PNGs per actor and build and `2d-bow-tracking.json`. Angle steps are in degrees per 1/60 s; attachment error and chin-to-collar distance are frontal SVG viewBox units.

`final-encoded-release.json` is the separate, hash-bound result of the application's `scripts/verify_cast_films.py --json OUTPUT` across the 54 photographic films, 18 live tracks and 30 gesture-return maps.
