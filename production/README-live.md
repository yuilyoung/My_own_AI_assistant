# Tracked speech and native gesture transitions

These commands use the assets in this archive and the matching app checkout.
Set WORK to the unpacked archive root and APP to the app repository root. The
authoring environment used MediaPipe 0.10.21, OpenCV contrib 4.11.0.86, NumPy
1.26.4, SciPy 1.17.1 and Pillow 13.0.0. MediaPipe Solutions FaceMesh uses the
models distributed in its wheel. The browser uses pre-rendered WebP and MP4
assets and does not need face detection or these Python packages.

When the studio head photo or expression donors change, register that
character's source files. The two updated outfits include their own new donors.

```bash
python "production/donor_landmarks.py" "$WORK/study/people/hana/data"
python "production/donor_landmarks.py" "$WORK/study/people/seorin/data"
python "production/export_live_portraits.py" "$WORK" "$WORK/study" "$APP/apps/web/src/cast-live" "$WORK/qa/live-mouths.webp"
```

The portrait exporter uses each actor's exact registered 384×640 opening frame
and own mouth donor, sets up 8 aperture levels × 3 rounding levels, and verifies
all patch boundaries agree with the actor's neutral skin. The example includes
the separate blink donor used in authored clips. Runtime mouth opening and
rounding follow the actual live audio analyser, and use the nearest decoded
body-frame transform for the current media time.

Generate the 18 registered body takes under video and live-tracks per the
native renderer instructions. Then verify the actual encoded bytes and write
the app matrices. Install all 54 final clips into apps/web/src/cast-video
before generating the silence-to-speech return maps.

```bash
python "$APP/scripts/prepare_live_cast_tracks.py" "$WORK" --web "$APP/apps/web/src"
python "$APP/scripts/prepare_cast_returns.py" --web "$APP/apps/web/src"
python "$APP/scripts/prepare_cast_returns.py" --web "$APP/apps/web/src" --check
"$APP/apps/web/node_modules/.bin/prettier" --write "$APP/apps/web/src/cast-live/tracks.json" "$APP/apps/web/src/cast-returns.json"
```

The live-track verifier checks all 18 complete 384×640 movies, the same 30 Hz
timeline, and compares the round-tripped affine transform to three independent
mouth-area templates per decoded frame. It rejects a peak residual above 2 px
or correlation below 0.75. Both generated JSON files bind each track/index to
the SHA-256 of its final movie. Each silent gesture's `match[i]` and `stop[i]`
index actual native frames on its return, skipping a bridge if either cut
would be visually worse than the direct cut. The authoring pass uses no more
than 22 source frames. The browser borrows a muted, fully buffered outgoing
player and bounds the return to 355 ms; a subsequent slow incoming decoder
holds the last real picture without playing the old soundtrack. Intermediate
PNG/JSON or a previous rendering's
index cannot authenticate replacement media.

The repository's scripts/avatar_studio_smoke.py drives the actual paired and
unpaired web app with Playwright in desktop Chromium and an emulated Pixel 7.
It checks the unmuted sample player; gesture interruption while the next
response is held; verified Korean live waveform, body time and mouth viewBox;
actor changes; and the natural speech-end transition with a delayed idle film.
