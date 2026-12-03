# Rebuild the photographed body performances

The archive contains each character's original studio exposures, registered expression donors and editable 30 Hz body performance. Set `WORK` to the unpacked source archive and `APP` to the matching application checkout. Use Python 3.12, NumPy, SciPy, OpenCV, MediaPipe 0.10.21 with its Solutions models, Pillow, a C++17 compiler, FFmpeg with libx264/AAC and ffprobe. The live-mouth guide specifies the package versions used for registration.

Extract the official RIFE ncnn Vulkan 20221029 Ubuntu distribution and set `RIFE` to its directory. This production used the bundled v4.6 model on the CPU. Its flownet.bin SHA-256 is `f334ed2260149ce0188a6dcf049844e8b0cdd912e01cbcfb63553157d2508958`. The production executable SHA-256 is `5c256556195216ddfca103073b0fd37e33e154c8aa40666775fcae8d6a6580b4`. [Official release](https://github.com/nihui/rife-ncnn-vulkan/releases/tag/20221029)

```bash
export OPENBLAS_NUM_THREADS=1
python "production/detect.py" "$WORK" hana isol seorin doyun jihu hyeonu
for actor in hana isol seorin doyun jihu hyeonu; do
  python "production/render_cast.py" "$WORK" "$APP" "$actor" \
    idle nod tilt intro dialogue bow greeting \
    --rife-bin "$RIFE/rife-ncnn-vulkan" --rife-model "$RIFE/rife-v4.6"
done
```

To examine an individual output frame before compression, select one take and pass `--frame 21 --out-frame frame21.png`. The C++ projection kernel compiles to the archive's `build/` directory on first use. The neutral full-body photograph defines the world coordinates of the hips, sternum and skull. Independent joint rotations are evaluated at every delivered frame. The shins and soles remain on their marks. Fabric identified as a skirt moves from the waist with a damped, delayed hem, while each hanging sleeve follows its own arm. Original photographed expressions follow the same face projection.

During a deep bow the cameras see the actor's crown, throat and shirt collar from different angles. MediaPipe and the source jawline locate the corresponding face and upper chest of the same actor in each still. Each angle maps to one projected bust with its hair around the clothing. RIFE then predicts intermediate exposures for the already registered upper-body photos with their shared studio background. The lower body follows the authored skeleton throughout. Ordinary breathing, nodding, tilting and talking use the continuously articulated native surface. Spoken takes include the application's actual recorded Korean previews. Hangul onset, nucleus and coda plus local audio level drive the mouth, with spectral-energy articulation where the aligned transcript has gaps.

The encoder writes a genuine 30 fps H.264 film and, for spoken takes, AAC from the matching local recording. Per-take decoded pose coordinates and output hashes are in `measurements/<actor>/`. The encoder also writes original-face to current-camera matrices for the silent idle, nod and tilt shots to `live-tracks/`.

After producing both hand actions according to their guide, install all nine finished films together. Keep each actor's separately authored portrait in the application. The installer generates its full-body poster from the same registered neutral as the start/end of the filmed performances and verifies the hashes of all 54 movies.

```bash
python "production/install_cast.py" "$WORK" "$APP"
```

Use `README-live.md` to install the matching registered mouth atlases, matrices and gesture returns. With all live and motion tracks installed, run the app's media verifier.

```bash
python "$APP/scripts/verify_cast_films.py" --json "$WORK/film-verification.json"
```
