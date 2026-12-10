"""Render neutral, greeting and Korean sample films directly at the output frame rate."""

import argparse
import hashlib
import json
import math
import os
import subprocess
import tempfile
import time
from pathlib import Path

import cv2
import numpy as np
from bow_bust import BowBust
from native_rig import H, PhotoRig, W
from performance import ACTORS, CAST, blink_at, controls
from photo_head import RegisteredHead
from scipy.interpolate import LinearNDInterpolator

FPS = 60
SILENT = {"idle": 4.8, "bow": 2.8, "nod": 2.3, "tilt": 2.65}
SPEECH = ("greeting", "intro", "dialogue")


def sha(path):
    return hashlib.sha256(path.read_bytes()).hexdigest()


class Line:
    def __init__(self, repo, actor, action):
        key = f"{actor}-{action}"
        self.audio = next(
            p
            for g in ("audio3d", "audio")
            if (p := repo / "apps/web/src" / g / (key + ".mp3")).is_file()
        )
        self.cues = json.loads(
            (repo / "apps/web/src/audio3d/korean-syllables.json").read_text()
        )[key]
        raw = subprocess.check_output(
            [
                "ffmpeg",
                "-v",
                "error",
                "-i",
                str(self.audio),
                "-ac",
                "1",
                "-ar",
                "16000",
                "-f",
                "s16le",
                "-",
            ]
        )
        self.samples = np.frombuffer(raw, dtype="<i2").astype("float32") / 32768
        self.duration = len(self.samples) / 16000
        # The body and voice share the decoded audio clock. Coarticulation changes
        # by onset/coda, not one generic open-mouth image at every syllable peak.
        self.max_energy = max(
            0.023, float(np.percentile(np.abs(self.samples), 86)) * 0.86
        )

    def accents(self, actor, action):
        # Pick the stressed vowel of a voiced group. Discard syllable taps too
        # close to another stronger accent; the head cannot follow phonemes.
        style = CAST[actor]
        choices = []
        first = style.bottom + style.hold + 1.05 if action == "greeting" else 0.35
        for start, end in zip(self.cues["start"], self.cues["end"], strict=True):
            center = (0.45 * start + 0.55 * end) / 1000
            if not first <= center <= self.duration - 0.42:
                continue
            i, j = int(start * 16), int(end * 16)
            span = self.samples[i:j]
            if len(span):
                rms = math.sqrt(float(np.mean(span * span)))
                strength = rms * math.sqrt(min(280, end - start) / 100)
                choices.append((strength, center))
        picked = []
        for strength, center in sorted(choices, reverse=True):
            if all(abs(center - prev) >= 1.10 * style.tempo for prev, _ in picked):
                picked.append((center, min(1.0, strength / self.max_energy)))
        return sorted(picked)

    def blink_centers(self, actor):
        style = CAST[actor]
        # Favor a release after a phrase rather than closing on its accent.
        gaps = [
            (end + min(150, (start - end) * 0.44)) / 1000
            for end, start in zip(
                self.cues["end"][:-1], self.cues["start"][1:], strict=True
            )
            if start - end > 105
        ]
        marks = []
        target = style.blink
        while target < self.duration - 0.25:
            near = [at for at in gaps if abs(at - target) < 0.58]
            at = min(near, key=lambda g: abs(g - target)) if near else target
            marks.append(at)
            target = at + style.breath * 0.92
        return marks

    def at(self, t):
        c = self.cues
        ms = t * 1000
        i = np.searchsorted(c["start"], ms, side="right") - 1
        k = round(t * 16000)
        piece = self.samples[max(0, k - 280) : k + 280]
        energy = math.sqrt(float(np.mean(piece * piece))) if len(piece) else 0.0
        if i < 0 or ms >= c["end"][i]:
            # Transcripts omit some real breaths and speech. Distinguish their
            # energy and spectral envelope on the decoded Korean recording.
            floor = max(0.005, min(0.012, self.max_energy * 0.105))
            if energy <= floor or len(piece) < 120:
                return 0.0, 0.1
            spec = np.abs(np.fft.rfft(piece * np.hanning(len(piece)), n=1024)) ** 2
            frequency = np.fft.rfftfreq(1024, 1 / 16000)
            low = float(spec[(frequency >= 220) & (frequency < 1000)].sum())
            middle = float(spec[(frequency >= 1000) & (frequency < 2800)].sum())
            upper = float(spec[frequency >= 3400].sum())
            sonority = (low + 0.35 * middle) / (low + middle + upper + 1e-12)
            strength = (
                float(np.clip((energy - floor) / (self.max_energy * 1.12), 0, 1))
                ** 0.72
            )
            return strength * (0.35 + 0.49 * sonority), float(
                np.clip(0.88 - middle / (low + middle + 1e-12), 0.08, 0.82)
            )
        start, end = c["start"][i], c["end"][i]
        s = (ms - start) / max(1, end - start)
        ch = ord(c["text"][i]) - 0xAC00
        initial = ch // 588 if ch >= 0 else 11
        vowel = (ch // 28) % 21 if ch >= 0 else 0
        coda = ch % 28 if ch >= 0 else 0
        if vowel in [0, 2, 4, 6, 9, 14]:
            target = 0.77
        elif vowel in [8, 12, 13, 17, 18, 20]:
            target = 0.39
        else:
            target = 0.56
        if initial in [6, 7, 8, 17]:
            on = np.clip((s - 0.17) / 0.34, 0, 1)
        else:
            on = 0.23 + 0.77 * np.clip((s + 0.02) / 0.34, 0, 1)
        if coda in [16, 17, 18, 19]:
            off = np.clip((1 - s) / 0.32, 0, 1)
        elif coda:
            off = 0.14 + 0.86 * np.clip((1 - s) / 0.30, 0, 1)
        else:
            off = 0.38 + 0.62 * np.clip((1 - s) / 0.22, 0, 1)
        level = np.clip((energy - 0.003) / self.max_energy, 0, 1) ** 0.75
        jaw = float(target * on * off * level)
        roundness = (
            0.84
            if vowel in [8, 9, 10, 11, 12, 13, 14, 15, 16, 17]
            else 0.04
            if vowel in [1, 3, 5, 7, 20]
            else 0.24
        )
        return jaw, roundness


class Take:
    def __init__(self, work, repo, actor):
        self.work = work
        self.actor = actor
        self.repo = repo
        self.rig = PhotoRig(work, actor)
        self.head = RegisteredHead(work, work / "study", self.rig)
        # Photo triangulation from this actor's actual three views supplies the
        # rigid skull depth for ordinary talking, small nods and tilts.
        r = self.rig
        r.face_interpolator = LinearNDInterpolator(
            r.face[:468], r.skull[2] + self.head.z[:468], fill_value=np.nan
        )
        r.calibrated_head = True
        r.base = r.geometry(r.xy)
        r.facial = r.geometry(r.face)
        self.self_expression = self.head.expressions[0]
        self.bust = None

    def configure(self, act):
        self.action = act
        if act in ("bow", "greeting") and self.bust is None:
            self.bust = BowBust(self.work, self.actor, self.rig, self.head)
        self.line = Line(self.repo, self.actor, act) if act in SPEECH else None
        self.duration = self.line.duration if self.line else SILENT[act]
        self.frames = (
            round(self.duration * FPS)
            if self.line is None
            else math.ceil(self.duration * FPS)
        )
        self.duration_frames = (self.frames - 1) / FPS
        delivery = CAST[self.actor]
        self.accents = self.line.accents(self.actor, act) if self.line else ()
        if self.line:
            self.blinks = self.line.blink_centers(self.actor)
        elif act == "bow":
            self.blinks = [delivery.bottom - 0.36]
        elif act == "nod":
            self.blinks = [0.49 * delivery.tempo]
        elif act == "tilt":
            self.blinks = [1.75 * delivery.tempo]
        else:
            self.blinks = [delivery.blink]

    def frame(self, n):
        t = n / FPS
        # Rest is shared with poster, gesture and live-mouth cuts. Close the
        # optical exposure gradually on entry and return the exact detail in UV
        # space before exit, never dissolve two different posed frames.
        distance = np.clip(min(n, self.frames - n - 1) / (0.24 * FPS), 0, 1)
        self.rig.photograph.rest_exposure = float(1 - distance**2 * (3 - 2 * distance))
        aperture, roundness = self.line.at(t) if self.line else (0.0, 0.1)
        c = controls(
            self.actor, self.action, t, self.duration_frames, aperture, self.accents
        )
        c["jaw_open"] = aperture
        blink = blink_at(t, self.blinks, CAST[self.actor].tempo)
        if self.action not in ("greeting", "bow"):
            xy, _, _ = self.rig.pose_points(self.rig.facial, c)
            # The single photographed surface transports skin, ears, hair, neck,
            # brooch and shirt together; shallow inclinations expose no new sides.
            tex = self.self_expression.render(
                aperture, roundness, blink, c["gaze_x"], c["gaze_y"], c["smile"]
            )
            film = self.rig.render(c, tex)
        else:
            xy = self.bust.pose_face(c)
            film = self.bust.render(c, aperture, roundness, blink)
        if n in (0, self.frames - 1) and aperture < 0.04:
            film = self.rig.image.copy()
            xy[:468] = self.rig.face[:468]
        return film, xy, c

    def encode(self):
        w = self.work
        a = self.actor
        action = self.action
        dest = w / "video" / a / (action + ".mp4")
        dest.parent.mkdir(parents=True, exist_ok=True)
        face = self.rig.face
        idx = [33, 263, 61, 291]
        base = np.column_stack([face[idx], np.ones(4)])
        trans = []
        measured = []
        t0 = time.monotonic()
        with tempfile.NamedTemporaryFile(
            suffix=".mp4", dir=dest.parent, delete=False
        ) as tmp:
            path = Path(tmp.name)
        args = [
            "ffmpeg",
            "-nostdin",
            "-v",
            "error",
            "-y",
            "-f",
            "rawvideo",
            "-pixel_format",
            "bgr24",
            "-video_size",
            f"{W}x{H}",
            "-framerate",
            str(FPS),
            "-i",
            "pipe:0",
        ]
        if self.line:
            args += [
                "-i",
                str(self.line.audio),
                "-map",
                "0:v:0",
                "-map",
                "1:a:0",
                "-c:a",
                "aac",
                "-b:a",
                "96k",
            ]
        else:
            args += ["-an"]
        args += [
            "-c:v",
            "libx264",
            "-threads",
            "2",
            "-preset",
            "medium",
            "-crf",
            "15",
            "-x264-params",
            "aq-mode=3:qcomp=0.72",
            "-pix_fmt",
            "yuv420p",
            "-movflags",
            "+faststart",
            str(path),
        ]
        process = subprocess.Popen(args, stdin=subprocess.PIPE)
        try:
            for n in range(self.frames):
                im, xy, c = self.frame(n)
                process.stdin.write(im.tobytes())
                trans.append(
                    np.linalg.lstsq(base, xy[idx], rcond=None)[0].T.round(7).tolist()
                )
                measured.append(
                    [
                        round(float(z), 3)
                        for z in [
                            *xy[152],
                            *xy[234],
                            *xy[454],
                            c["neck_pitch"],
                            c["head_pitch"],
                            c["body_pitch"],
                        ]
                    ]
                )
            process.stdin.close()
            status = process.wait()
            if status:
                raise RuntimeError(f"ffmpeg {status} for {a}/{action}")
            os.replace(path, dest)
        finally:
            if process.poll() is None:
                process.kill()
                process.wait()
            path.unlink(missing_ok=True)
        out = w / "measurements" / a
        out.mkdir(exist_ok=True, parents=True)
        (out / (action + ".json")).write_text(
            json.dumps(
                {
                    "fps": FPS,
                    "frames": measured,
                    "fields": [
                        "chin_x",
                        "chin_y",
                        "right_temple_x",
                        "right_temple_y",
                        "left_temple_x",
                        "left_temple_y",
                        "neck_pitch",
                        "skull_pitch",
                        "body_pitch",
                    ],
                    "video_sha256": sha(dest),
                    "audio_sha256": sha(self.line.audio) if self.line else None,
                    "exposure_interpolation": "fixed-material-chart"
                    if action in ("greeting", "bow")
                    else "registered-sensor-texture",
                },
                separators=(",", ":"),
            )
            + "\n"
        )
        if action in ("idle", "nod", "tilt"):
            d = w / "live-tracks"
            d.mkdir(exist_ok=True)
            (d / f"{a}-{action}.json").write_text(
                json.dumps(
                    {
                        "fps": FPS,
                        "size": [W, H],
                        "transform": "2x3 original xy to frame xy affine",
                        "faceIndices": idx,
                        "frames": trans,
                    },
                    separators=(",", ":"),
                )
                + "\n"
            )
        print(
            a,
            action,
            self.frames,
            f"{time.monotonic() - t0:.1f}s",
            sha(dest)[:12],
            flush=True,
        )


def main():
    p = argparse.ArgumentParser(description=__doc__)
    p.add_argument("work", type=Path)
    p.add_argument("repo", type=Path)
    p.add_argument("actor", choices=ACTORS)
    p.add_argument("actions", nargs="+", choices=(*SPEECH, *SILENT))
    p.add_argument("--frame", type=int)
    p.add_argument("--out-frame", type=Path)
    args = p.parse_args()
    take = Take(args.work, args.repo, args.actor)
    for action in args.actions:
        take.configure(action)
        if args.frame is not None:
            if (
                len(args.actions) != 1
                or args.out_frame is None
                or not 0 <= args.frame < take.frames
            ):
                p.error("One action, valid frame and --out-frame are required")
            cv2.imwrite(str(args.out_frame), take.frame(args.frame)[0])
            return
        take.encode()


if __name__ == "__main__":
    main()
