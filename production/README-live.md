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
rounding follow the actual live audio analyser, and use the body transform for the frame
most recently presented at the player’s media time.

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

The live-track verifier checks the 60 Hz timeline of all 18 complete 384×640
films and compares the rounded affine transform against three mouth-area
templates in each decoded frame. A peak residual above 2 pixels or correlation
below 0.75 fails the check. Each exported track and return index contains the
SHA-256 of its encoded film.

For each silent action, the return index compares the visible pose and its
direction of travel over 50 ms. Its `match[i]` and `stop[i]` select frames in
the outgoing take. The search window spans at most 57 frames at 60 Hz (950 ms). The
player reads the media time of the presented frame, keeps that decoder when the
return is buffered, and plays the remaining filmed motion at its native speed.
The player allows 475 ms for the seek, then resets that stall timer whenever a
newer frame appears. A decoder recovering from several short delays can still
show the whole gesture. A subsequent actor selection cancels the old take.
When the same idle film continues under live
speech, its phase carries over. Jaw opening uses a 35 ms time constant, release
52 ms and lip rounding 80 ms. These use elapsed time so the jaw can settle
during Korean speech pauses at different display rates. The new tracks contain
3,510 frames. Across three templates per frame the maximum registration error
was 1.00 pixel and the minimum correlation was 0.880.

In Chromium, switching from Seorin's bow at 1.10 s to the introduction kept
audio paused throughout the return. The largest adjacent sampled image change
fell from 4.04 to 3.11 on desktop and to 3.14 in the Pixel 7 profile on the
0–255 RGB scale. Waiting for the full return increased the click-to-speech
time from 591 to 1,208 ms on desktop and from 583 to 1,235 ms on mobile.
[`gesture-handoff.json`](../verification/motion-repair/gesture-handoff.json)

For the 18 bundled Korean samples, `verification/speech/analyze.py` compares
the decoded AAC with the original recording and tracks the mouth in each
decoded image independently of the renderer. The audio correlations were
0.9975–0.9999 and the simultaneous correlations between mouth motion and
speech energy were 0.5851–0.7947. The per-film source hashes, tracking
coverage, and quiet and voiced measurements are in
[`korean-samples.json`](../verification/motion-repair/korean-samples.json).

The repository's scripts/avatar_studio_smoke.py drives the actual paired and
unpaired web app with Playwright in desktop Chromium and an emulated Pixel 7.
It checks the unmuted sample player; gesture interruption while the next
response is held; verified Korean live waveform, body time and mouth viewBox;
actor changes; and the natural speech-end transition with a delayed idle film.

To verify phase continuity against a built app, start the phase probe with the
app checkout in `APP`. It drives a local gateway with the recorded Korean sample
on desktop and mobile and writes the trace to the requested output directory.

```bash
APP="$APP" python verification/browser/phase.py "$APP/apps/web/dist" after --output "$WORK/qa/phase" --require-continuity
```
