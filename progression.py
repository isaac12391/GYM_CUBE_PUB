"""Workout XP calculation using provisional exercise benchmarks."""

import math
from collections import defaultdict
from typing import NamedTuple


XP_PER_LEVEL = 1000

# Approximate estimated one-rep-max targets as multiples of body weight.
BENCHMARKS = {
    "Bench Press": 1.0,
    "Incline Bench Press": 0.8,
    "Decline Bench Press": 1.0,
    "Close Grip Bench Press": 0.8,
    "Squat": 1.25,
    "Front Squat": 1.0,
    "Deadlift": 1.5,
    "Romanian Deadlift": 1.1,
    "Overhead Press": 0.6,
    "Barbell Row": 0.8,
}


def level_for_experience(experience):
    return experience // XP_PER_LEVEL + 1


class WorkoutAward(NamedTuple):
    xp: int
    volume_kg: float
    previous_total: int
    total: int

    @property
    def level(self):
        return level_for_experience(self.total)

    @property
    def leveled_up(self):
        return self.level > level_for_experience(self.previous_total)


def strength_ratio(name, best_estimate_kg, body_weight_kg):
    target = BENCHMARKS.get(name)
    if body_weight_kg is None or target is None:
        return None
    return best_estimate_kg / (body_weight_kg * target)


def workout_xp(sets, body_weight_kg):
    """Return rounded XP and weighted volume for (name, kind, kg, reps) sets."""
    volumes = defaultdict(float)
    best = defaultdict(float)
    reps_xp = 0
    for name, kind, weight, reps in sets:
        if kind == "reps_only":
            reps_xp += reps
        else:
            volumes[name] += weight * reps
            best[name] = max(best[name], weight * (1 + min(reps, 12) / 30))
    xp = float(reps_xp)
    for name, volume in volumes.items():
        ratio = strength_ratio(name, best[name], body_weight_kg)
        multiplier = 1.0 if ratio is None else 1.0 + min(1.0, ratio)
        xp += volume / 20 * multiplier
    return math.floor(xp + 0.5), sum(volumes.values())
