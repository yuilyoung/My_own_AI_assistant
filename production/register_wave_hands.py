from pathlib import Path
import argparse, json
import numpy as np, cv2
import mediapipe as mp

cli = argparse.ArgumentParser(
    description="Locate the wrist seam and finger tips of foreshortened waving hands."
)
cli.add_argument("work", type=Path)
cli.add_argument("actors", nargs="+")
args = cli.parse_args()
root = args.work
with mp.solutions.hands.Hands(
    static_image_mode=True,
    max_num_hands=1,
    model_complexity=1,
    min_detection_confidence=0.32,
) as detector:
    for actor in args.actors:
        anns = {}
        for name in ["body-front", "quarter-wave", "mid-wave", "upper-wave", "wave"]:
            if not (root / "registration" / actor / (name + ".npz")).exists():
                continue
            src = np.load(root / "registration" / actor / (name + ".npz"))
            im = src["image"]
            j = src["joints"]
            c = j[16]
            l = int(max(0, c[0] - 73))
            r = int(min(im.shape[1], c[0] + 73))
            t = int(max(0, c[1] - 75))
            b = int(min(im.shape[0], c[1] + 72))
            test = cv2.resize(im[t:b, l:r], (384, 384), interpolation=cv2.INTER_CUBIC)
            res = detector.process(cv2.cvtColor(test, cv2.COLOR_BGR2RGB))
            if res.multi_hand_landmarks:
                pts = np.array(
                    [
                        [l + p.x * (r - l), t + p.y * (b - t)]
                        for p in res.multi_hand_landmarks[0].landmark
                    ]
                )
                anns[name] = pts.round(2).tolist()
                print(
                    actor,
                    name,
                    "wrist",
                    j[16].round(),
                    pts[0].round(),
                    "index",
                    pts[8].round(),
                    flush=True,
                )
        (root / "registration" / actor / "wave-hand.json").write_text(
            json.dumps(anns) + "\n"
        )
