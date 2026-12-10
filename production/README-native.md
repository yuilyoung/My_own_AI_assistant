# Rebuild the photographed body performances

The archive contains each character's original studio exposures, registered expression donors and editable 60 Hz body performance. Set `WORK` to the unpacked source archive and `APP` to the matching application checkout. Use Python 3.12, NumPy, SciPy, OpenCV, MediaPipe 0.10.21 with its Solutions models, Pillow, a C++17 compiler, FFmpeg with libx264/AAC and ffprobe. The live-mouth guide specifies the package versions used for registration.

```bash
export OPENBLAS_NUM_THREADS=1 OMP_NUM_THREADS=1
for actor in hana isol seorin doyun jihu hyeonu; do
  python "production/render_cast.py" "$WORK" "$APP" "$actor" \
    idle nod tilt intro dialogue bow greeting
done
```

The source packs include the measured registrations for these exposures. After replacing a source photograph, repeat its registration using `production/detect.py`. To examine an individual output frame before compression, select one take and pass `--frame 21 --out-frame frame21.png`. The C++ projection kernel compiles to the archive's `build/` directory on first use. The neutral full-body photograph defines the world coordinates of the hips, sternum and skull. Independent joint rotations are evaluated at every delivered frame. The shins and soles remain on their marks. Fabric identified as a skirt moves from the waist with a damped, delayed hem, while each hanging sleeve follows its own arm. The outer collar and upper arm follow the same clavicle, which lifts with the ribcage. Each performer has a timed weight shift, breath, gaze change and listening response. In the bow, the head initiates the movement, the chest follows, and the hanging arms settle last. The chest begins to rise before the performer reestablishes eye contact.

For deep bows and spoken greetings, full-body photographs supply the upright, intermediate and lowered postures. Five actors use three photographs. Jihu uses five, including the archived `medium-bow` and `medium-high-bow` exposures. His ear height sets the timing of each photographed posture. The pelvis determines the horizontal registration of each intermediate photograph, with a smooth falloff toward the planted feet. At the hair and garment boundary, signed distances to the photographed foreground masks produce a single moving contour. The neutral and lowered camera coordinates of actor-specific clothing marks are in `bow-material.csv`. Collar tips, buttons, hems and hair ends in the intermediate exposure are located by normalized cross-correlation. A measured intermediate coordinate can be entered in the optional `mid_x` and `mid_y` columns, as on Doyun’s narrow silver lapel. The face outlines, joints, silhouette and garment landmarks anchor a three-pixel lattice using moving least squares. DIS optical flow refines the correspondence once per adjacent pair, with a forward/backward consistency check. Update the garment coordinates when replacing a costume or changing the camera.

Each displayed frame carries these material coordinates to its new pose. The head starts the bow before the torso. The photos determine how the jaw covers the throat and how the shoulders and clothing overlap. Both captured postures contribute to the transition, with a shorter changeover at edges where the aligned sources disagree. Knee and ankle landmarks register the lower legs to the floor, and the resting exposure supplies the soles. These photographs describe a frontal camera view. The measurements record their projected features.

The renderer filters the original source PNG at twice the displayed resolution before sampling it at subpixel coordinates. The resting exposure supplies the neutral colour and contrast. This reduces changes in fine hair and fabric texture between adjacent frames.

The upper lid moves across the visible iris, and mouth aperture varies continuously with the audio. Stressed syllables and pauses in each recording set the pace of head accents and blinks.

The encoder samples the rig and expressions at each timestamp `frame / 60` and writes constant-rate 60 fps H.264. Spoken takes include AAC from the matching local recording and occupy `ceil(decoded_audio_seconds × 60)` frames. Per-take projected pose coordinates and output hashes are in `measurements/<actor>/`. The encoder also writes original-face to current-camera matrices for the silent idle, nod and tilt shots to `live-tracks/`.

After producing both hand actions according to their guide, install all nine finished films together. Keep each actor's separately authored portrait in the application. The installer generates its full-body poster from the same registered neutral as the start/end of the filmed performances and verifies the hashes of all 54 movies.

```bash
python "production/install_cast.py" "$WORK" "$APP"
```

Use `README-live.md` to install the matching registered mouth atlases, matrices and gesture returns. With all live and motion tracks installed, run the app's media verifier.

```bash
python "$APP/scripts/verify_cast_films.py" --json "$WORK/film-verification.json"
```
