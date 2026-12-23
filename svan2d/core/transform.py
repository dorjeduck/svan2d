"""Transforms as data: a list of steps, for SVG to print and Skia to apply.

A step is in SVG's terms: y points down, a positive angle turns clockwise. The
first step is the outermost, as in an SVG transform attribute, so a point goes
through them from the last to the first.
"""

from __future__ import annotations

import math
from dataclasses import dataclass
from typing import TypeAlias


@dataclass(frozen=True)
class Translate:
    x: float
    y: float


@dataclass(frozen=True)
class Rotate:
    degrees: float


@dataclass(frozen=True)
class Scale:
    x: float
    y: float


@dataclass(frozen=True)
class SkewX:
    degrees: float


@dataclass(frozen=True)
class SkewY:
    degrees: float


Transform: TypeAlias = tuple[Translate | Rotate | Scale | SkewX | SkewY, ...]


def svg_transform(transform: Transform) -> str:
    """The transform as the text of an SVG transform attribute."""
    parts = []
    for step in transform:
        match step:
            case Translate(x, y):
                parts.append(f"translate({x},{y})")
            case Rotate(degrees):
                parts.append(f"rotate({degrees})")
            case Scale(x, y):
                parts.append(f"scale({x})" if x == y else f"scale({x},{y})")
            case SkewX(degrees):
                parts.append(f"skewX({degrees})")
            case SkewY(degrees):
                parts.append(f"skewY({degrees})")
    return " ".join(parts)


def transformed_point(transform: Transform, x: float, y: float) -> tuple[float, float]:
    """Where the transform takes a point."""
    for step in reversed(transform):
        match step:
            case Translate(dx, dy):
                x, y = x + dx, y + dy
            case Rotate(degrees):
                cos, sin = math.cos(math.radians(degrees)), math.sin(math.radians(degrees))
                x, y = x * cos - y * sin, x * sin + y * cos
            case Scale(sx, sy):
                x, y = x * sx, y * sy
            case SkewX(degrees):
                x += y * math.tan(math.radians(degrees))
            case SkewY(degrees):
                y += x * math.tan(math.radians(degrees))
    return x, y
