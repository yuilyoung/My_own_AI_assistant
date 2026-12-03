"""Coordinate interpolation for subject-tracked evidence crops."""

import numpy as np


def landmark_at(samples, frame, landmark):
    times = [sample["f"] for sample in samples]
    coordinates = np.array([sample[landmark] for sample in samples])
    return np.array([np.interp(frame, times, axis) for axis in coordinates.T])
