"""Glide performance from a three-point polar (spec 004, AC2).

The sink rate is a parabola through the three points, ``sink(v) = a v² + b v + c`` (v in m/s),
made worse by the settings' sink factor. In a headwind ``w`` the best glide over the ground is
flown at ``v = w + sqrt(w² + (c + b w) / a)`` (where d/dv of (v - w) / sink(v) is zero).
"""

from __future__ import annotations

import math
from dataclasses import dataclass

KMH = 1 / 3.6


class PolarError(ValueError):
    """The three points do not describe a usable polar."""


@dataclass(frozen=True)
class Glide:
    ratio: float  # metres forward over the ground per metre of height lost
    speed_kmh: float  # airspeed flown


@dataclass(frozen=True)
class Polar:
    a: float
    b: float
    c: float
    sink_factor: float

    @classmethod
    def from_points(cls, points: tuple[tuple[float, float], ...], sink_factor: float) -> Polar:
        (v1, s1), (v2, s2), (v3, s3) = ((v * KMH, s) for v, s in points)
        denominator = (v1 - v2) * (v1 - v3) * (v2 - v3)
        if denominator == 0:
            raise PolarError("the three polar points need three different speeds")
        a = (v3 * (s2 - s1) + v2 * (s1 - s3) + v1 * (s3 - s2)) / denominator
        b = (v3 * v3 * (s1 - s2) + v2 * v2 * (s3 - s1) + v1 * v1 * (s2 - s3)) / denominator
        c = (v2 * v3 * (v2 - v3) * s1 + v3 * v1 * (v3 - v1) * s2 + v1 * v2 * (v1 - v2) * s3) / (
            denominator
        )
        if a <= 0:
            raise PolarError("the polar points do not curve upwards (sink must grow with speed)")
        polar = cls(a, b, c, sink_factor)
        if polar.sink(math.sqrt(c / a) if c > 0 else v1) <= 0:
            raise PolarError("the polar gives no sink at some speed")
        return polar

    def sink(self, v_mps: float) -> float:
        """Sink rate (m/s, positive) at airspeed ``v_mps``, already made worse."""
        return (self.a * v_mps * v_mps + self.b * v_mps + self.c) * self.sink_factor

    def best_glide(self, headwind_kmh: float) -> Glide:
        w = headwind_kmh * KMH
        inside = w * w + (self.c + self.b * w) / self.a
        if inside <= 0:
            raise PolarError("the polar has no best-glide speed for this wind")
        v = w + math.sqrt(inside)
        if v <= w:
            raise PolarError("the glider cannot make progress against this headwind")
        return Glide(ratio=(v - w) / self.sink(v), speed_kmh=v / KMH)
