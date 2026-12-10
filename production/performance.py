"""Continuous, actor-specific performance in seconds, sampled by the output camera."""

import math
from dataclasses import dataclass


@dataclass(frozen=True)
class Delivery:
    # Phrase spacing, weight-transfer side, bow bottom/release, listening nod
    # amplitude, second acknowledgment, breath period, and first idle blink.
    tempo: float
    side: int
    bottom: float
    hold: float
    nod: float
    echo: float
    breath: float
    blink: float


CAST = {
    "hana": Delivery(0.87, 1, 0.91, 0.13, 12.4, 0.37, 3.56, 1.17),
    "isol": Delivery(0.96, 1, 1.01, 0.16, 11.2, 0.17, 3.91, 1.83),
    "seorin": Delivery(1.12, -1, 1.13, 0.20, 9.8, 0.00, 4.72, 2.58),
    "doyun": Delivery(0.91, -1, 0.95, 0.12, 12.0, 0.28, 3.72, 1.52),
    "jihu": Delivery(1.04, 1, 1.08, 0.17, 10.6, 0.12, 4.28, 2.19),
    "hyeonu": Delivery(1.16, -1, 1.18, 0.18, 9.5, 0.00, 4.59, 2.76),
}
ACTORS = tuple(CAST)


def ramp(t, a, b):
    x = max(0.0, min(1.0, (t - a) / (b - a)))
    return x * x * x * (x * (6 * x - 15) + 10)


def arc(t, a, b, c, d):
    return ramp(t, a, b) * (1 - ramp(t, c, d))


def blink_at(t, centers, tempo):
    # Lid closure is faster than reopening. Centers are the instant of contact.
    return max(
        (arc(t, b - 0.064 * tempo, b, b + 0.013, b + 0.134 * tempo) for b in centers),
        default=0.0,
    )


def controls(actor, action, t, duration, mouth=0.0, accents=()):
    p = CAST[actor]
    side = p.side
    tempo = p.tempo
    e = arc(t, 0, 0.27 * tempo, duration - 0.33 * tempo, duration)
    bow = action in ("bow", "greeting")
    speaking = action in ("greeting", "intro", "dialogue")
    i = ACTORS.index(actor)

    # Inspiratory rise is slightly faster than expiratory settling. Breath,
    # weight and eye fixation have distinct clocks, anchored at the neutral seam.
    phase = 0.68 * i + 0.31
    angle = t * 2 * math.pi / p.breath
    breath = e * (math.sin(angle + phase) - 0.16 * math.cos(2 * angle + phase))
    delayed_breath = e * math.sin(angle - 0.17 + phase)
    settle = e * (
        0.74 * math.sin(t * 1.21 / tempo + phase)
        + 0.26 * math.sin(t * 2.03 / tempo - phase)
    )
    listen = arc(t, 0.19 * tempo, 1.14 * tempo, 1.92 * tempo, 3.15 * tempo)
    # Take a side, then listen there. A standing person does not oscillate the
    # pelvis, chest and head together on every breath and every syllable.
    interest = arc(t, 0.18 * tempo, 1.06 * tempo, duration * 0.66, duration - 0.24)
    weight = side * (0.13 * settle + (0.82 if bow else 0.64) * e * interest)

    def listening_nod(s):
        lead = arc(s, 0.10, 0.51, 0.53, 1.13)
        release = arc(s, 0.73, 1.04, 1.10, 1.45)
        echo = arc(s, 1.10, 1.43, 1.45, 1.91)
        return lead - 0.11 * release + p.echo * echo

    def inflection(s):
        # Beat tops land on sustained, voiced Korean syllables selected from
        # this recording. Do not key the body to the chattering syllable rate.
        return sum(
            strength * arc(s, at - 0.26 * tempo, at, at + 0.014, at + 0.43 * tempo)
            for at, strength in accents
        )

    def accent(s):
        if action == "nod":
            return listening_nod(s / tempo)
        if speaking:
            return (0.46 if action == "dialogue" else 0.36) * inflection(s)
        return 0.0

    def incline(s):
        if action == "tilt":
            return arc(s / tempo, 0.15, 0.91, 1.00, 2.04)
        if speaking:
            return (0.29 if action == "dialogue" else 0.16) * arc(
                s, duration * 0.28, duration * 0.43, duration * 0.55, duration * 0.77
            )
        return 0.0

    def hinge(s):
        if not bow:
            return 0.0
        # Separate acceleration into the hinge and deceleration into contact.
        # Small continued travel through the bottom avoids a held photograph.
        b = p.bottom
        return 0.94 * arc(s, 0.13, b, b + p.hold, b + p.hold + 0.96) + 0.06 * arc(
            s, 0.19, b + 0.14, b + p.hold + 0.025, b + p.hold + 1.04
        )

    torso = hinge(t)
    head = hinge(t + 0.085)
    arm = hinge(t - 0.068)
    arm_late = hinge(t - 0.11)
    # Lead with the eyes and skull, then the ribcage. On rising, re-establish
    # the eyes after the chest has started to lift. Feet stay planted.
    if bow:
        recovery = arc(
            t,
            p.bottom + p.hold,
            p.bottom + p.hold + 0.30,
            p.bottom + p.hold + 0.48,
            p.bottom + p.hold + 0.93,
        )
        head += 0.20 * recovery
    bend = (32.0, 32.5, 32.8, 31.7, 32.2, 32.7)[i]
    nod = accent(t)
    chest_nod = accent(t - 0.095)
    tilt = incline(t)
    body_tilt = incline(t - 0.14)
    attention = e * arc(t, 0.11 * tempo, 0.21 * tempo, 0.61 * tempo, 0.83 * tempo)
    glance = e * arc(
        t,
        duration * 0.47,
        duration * 0.47 + 0.10,
        duration * 0.53 + 0.06,
        duration * 0.53 + 0.23,
    )
    eye = side * (0.57 * attention - 0.44 * glance + 0.20 * incline(t + 0.12))
    # The listener turns towards the other person first. The speaking side
    # answers with a smaller shoulder turn after the head has arrived.
    orient = arc(
        t, 0.08 * tempo, 0.71 * tempo, duration - 0.91 * tempo, duration - 0.08
    )
    shoulder_orient = arc(
        t, 0.25 * tempo, 1.02 * tempo, duration - 1.09 * tempo, duration - 0.18
    )
    turn = {"nod": 1.25, "tilt": 2.1, "bow": 1.15, "greeting": 1.45}.get(action, 3.6)
    head_turn = side * (turn * orient + 1.25 * tilt) + 0.30 * settle
    # In the seated reference the eye line rolls about seven degrees while
    # the shoulders remain near level. For speech, use the first measured
    # accent rather than running the same beat on every recording.
    listening = 0.0
    shoulder_reply = 0.0
    if action in ("idle", "dialogue"):
        onset = (1.3 + 0.12 * i) * tempo
        if action == "dialogue" and accents:
            onset = min(accents[0][0], duration * 0.40)
        beat = (t - onset) / tempo
        listening = side * arc(beat, -0.18, 0.24, 0.36, 0.77)
        shoulder_reply = -side * arc(beat, 0.02, 0.43, 0.50, 0.91)
        eye += side * 0.34 * arc(beat, -0.28, -0.12, 0.12, 0.44) * e
    body_pitch = bend * torso + 1.7 * chest_nod + 0.22 * breath
    head_pitch = bend * torso + 12.8 * head + 0.84 * p.nod * nod + 0.12 * delayed_breath
    point = e * (0.58 * inflection(t - 0.14) if speaking else 0.49 * body_tilt)
    warmth = e * (0.15 + 0.10 * listen + (0.11 if speaking else 0.0) * inflection(t))
    smile = warmth * (1.0 - min(1.0, mouth * 1.7)) * (1.0 - head)
    body_roll = -1.83 * side * body_tilt + 0.46 * weight + 0.85 * shoulder_reply * e
    elbow = 4.6 * point + 0.30 * delayed_breath
    return {
        "smile": smile,
        "follow_sleeve": min(1.0, 2 * torso),
        "gaze_x": eye,
        "gaze_y": e * (0.50 * head - 0.26 * attention + 0.13 * nod),
        "cloth_dx": e * 1.05 * math.sin(1.32 * (t - 0.14) + phase)
        + 0.58 * body_tilt * side,
        "body_pitch": body_pitch,
        "body_yaw": 1.42 * side * shoulder_orient + 0.65 * weight + 1.18 * point,
        "body_roll": body_roll,
        "neck_pitch": body_pitch + 8.0 * head + 2.4 * accent(t - 0.038),
        "neck_yaw": 1.32 * weight + 0.46 * head_turn,
        "neck_roll": 2.84 * side * tilt + 0.38 * weight + 2.1 * listening * e,
        "head_pitch": head_pitch,
        "head_yaw": head_turn,
        "head_roll": 10.2 * tilt * side + 0.63 * weight + 6.8 * listening * e,
        "pelvis_x": 2.13 * weight + 1.05 * body_tilt * side,
        "pelvis_y": 1.72 * torso + 0.08 * breath,
        "pelvis_z": -8.2 * torso,
        # Each clavicle rotates from the sternum. The arm length below it
        # remains fixed as shoulders respond to breathing and a weight transfer.
        "clavicle": [
            -0.85 * breath + 0.63 * weight + 0.80 * point,
            0.82 * breath + 0.58 * weight - 0.38 * point,
        ],
        "arm_pitch": [
            body_pitch - (bend - 1.9) * arm + elbow,
            body_pitch - (bend - 1.4) * arm - 0.68 * elbow,
        ],
        "arm_yaw": [1.24 * weight + 1.75 * point, 1.17 * weight - 0.92 * point],
        "arm_roll": [
            0.69 * weight + 5.50 * arm + point,
            0.57 * weight - 5.30 * arm - 0.69 * point,
        ],
        "fore_pitch": [
            body_pitch - (bend - 0.8) * arm_late - 1.85 * point,
            body_pitch - (bend - 1.0) * arm_late + 2.9 * point,
        ],
        "fore_yaw": [1.34 * weight + 1.54 * point, 1.21 * weight - 0.93 * point],
        "fore_roll": [
            0.84 * weight + 5.80 * arm_late + 1.68 * point,
            0.76 * weight - 5.70 * arm_late - 2.05 * point,
        ],
    }
