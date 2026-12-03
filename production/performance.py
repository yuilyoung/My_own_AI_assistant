"""Continuous neutral-to-neutral joint performances in the photographic camera frame."""

import math

import numpy as np

ACTORS = ("hana", "isol", "seorin", "doyun", "jihu", "hyeonu")


def ramp(t, a, b):
    x = np.clip((t - a) / (b - a), 0.0, 1.0)
    return x * x * x * (x * (6 * x - 15) + 10)


def arc(t, a, b, c, d):
    return float(ramp(t, a, b) * (1 - ramp(t, c, d)))


def controls(actor, action, t, duration, mouth=0.0):
    i = ACTORS.index(actor)
    phi = [0.3, 1.65, 1.04, 0.72, 2.1, 2.62][i]
    e = arc(t, 0.005, 0.26, max(0.28, duration - 0.32), duration - 0.012)
    if action == "idle":
        cyc = t / max(0.1, (duration - 1 / 30)) * 2 * math.pi
        weight = math.sin(cyc + phi) - math.sin(phi)
        breath = math.sin(cyc + phi * 0.3) - math.sin(phi * 0.3)
        sway = e * weight
        inhale = e * breath
    else:
        sway = e * (math.sin(1.47 * t + phi) - math.sin(phi)) * 0.7
        inhale = e * (math.sin(t * 1.71 + phi) - math.sin(phi)) * 0.75
    speaking = action in ("intro", "dialogue", "greeting")
    bow = action in ("bow", "greeting")
    nod = 0.0
    tilt = 0.0
    gaze = 0.0
    point = 0.0
    if action == "nod":
        nod = arc(t, 0.12, 0.51, 0.66, 1.01) + 0.55 * arc(t, 1.12, 1.52, 1.58, 2.03)
    if action == "tilt":
        tilt = arc(t, 0.13, 0.76, 1.33, 2.12)
        gaze = 0.9 * tilt
    if speaking:
        nod = 0.34 * arc(
            t,
            2.25 if bow else 0.2,
            2.62 if bow else 0.59,
            2.70 if bow else 0.68,
            3.14 if bow else 1.12,
        ) + 0.28 * arc(t, duration * 0.53, duration * 0.61, duration * 0.66, duration * 0.75)
        tilt = (0.34 if action == "dialogue" else 0.21) * arc(
            t, duration * 0.25, duration * 0.38, duration * 0.56, duration * 0.74
        )
        gaze = (0.7 if action == "intro" else 1.3) * tilt
        point = arc(t, duration * 0.30, duration * 0.43, duration * 0.53, duration * 0.69)
    head_b = arc(t, 0.10, 0.96, 1.15, 2.15) if bow else 0.0
    body_b = arc(t, 0.17, 1.04, 1.12, 2.05) if bow else 0.0
    arm_b = arc(t, 0.22, 1.12, 1.21, 2.10) if bow else 0.0
    # Casual greetings hinge from the hips. The back of the neck and crown
    # rotate as a connected chain. No bone has a scale channel.
    bend = [34.0, 34.1, 32.8, 34.2, 31.8, 33.6][i]
    headpitch = bend * body_b + 17.3 * head_b + 8.5 * nod
    bodypitch = bend * body_b + 1.9 * nod + 0.55 * inhale
    neckpitch = bodypitch + 14.3 * head_b + 3.0 * nod
    tiltdir = 1 if i in (0, 1, 4) else -1
    eye = arc(t, 0.13, 0.32, min(0.76, duration * 0.27), min(1.28, duration * 0.46))
    eye2 = arc(t, duration * 0.46, duration * 0.48, duration * 0.63, duration * 0.69)
    smile = 0.0
    if actor in ("hana", "seorin"):
        # Hana meets the visitor's eyes early, then tilts slightly while speaking.
        # Seorin sustains eye contact longer and releases the inclination slowly.
        if speaking:
            warmth = arc(
                t,
                0.32 if actor == "hana" else 0.46,
                0.60 if actor == "hana" else 0.94,
                duration * 0.72,
                duration * 0.92,
            )
            smile = warmth * (0.25 if actor == "hana" else 0.21) * (1.0 - min(1.0, mouth * 3.0))
            gaze *= 0.73 if actor == "hana" else 0.46
        if bow:
            smile += 0.15 * arc(t, 1.99, 2.22, 2.42, min(duration, 2.70))
    return dict(
        smile=smile,
        follow_sleeve=min(1.0, 2 * body_b),
        gaze_x=e * (eye * (0.45 + gaze * 0.2) * tiltdir - eye2 * 0.38),
        gaze_y=e * (-0.12 * eye + 0.42 * head_b + 0.12 * eye2),
        cloth_dx=e * (1.22 * math.sin(1.38 * (t - 0.115) + phi) - 1.22 * math.sin(phi))
        + 0.28 * tilt * tiltdir,
        body_pitch=bodypitch,
        body_yaw=1.3 * sway + 0.9 * point,
        body_roll=-1.65 * tilt * tiltdir + 0.42 * sway,
        neck_pitch=neckpitch,
        neck_yaw=1.6 * sway + gaze,
        neck_roll=tilt * tiltdir * 2.2 + 0.4 * sway,
        head_pitch=headpitch + 0.52 * inhale + 0.22 * mouth,
        head_yaw=1.6 * sway + gaze * 2.9,
        head_roll=10.2 * tilt * tiltdir + 0.62 * sway,
        pelvis_x=1.7 * sway + 0.85 * tilt * tiltdir,
        pelvis_y=2.7 * body_b + 0.3 * inhale,
        pelvis_z=-10.0 * body_b,
        arm_pitch=[
            bodypitch - 31.2 * arm_b + 2 * point,
            bodypitch - 31 * arm_b - 1 * point,
        ],
        arm_yaw=[1.2 * sway + 1.7 * point, 1.2 * sway - 0.9 * point],
        arm_roll=[
            0.65 * sway + 5.5 * arm_b + 0.76 * point,
            0.65 * sway - 5.3 * arm_b - 0.65 * point,
        ],
        fore_pitch=[
            bodypitch - 33.2 * arm_b - 1.8 * point,
            bodypitch - 33 * arm_b + 2.8 * point,
        ],
        fore_yaw=[1.3 * sway + 1.5 * point, 1.3 * sway - 0.9 * point],
        fore_roll=[
            0.8 * sway + 5.8 * arm_b + 1.65 * point,
            0.8 * sway - 5.7 * arm_b - 2.0 * point,
        ],
    )
