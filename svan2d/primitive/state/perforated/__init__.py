"""Perforated shapes submodule - shapes with vertex_loops."""

from .base import (
    Astroid,
    Circle,
    Ellipse,
    PerforatedVertexState,
    Polygon,
    Rectangle,
    Shape,
    Square,
    Star,
)
from .circle import PerforatedCircleState
from .ellipse import PerforatedEllipseState
from .polygon import PerforatedPolygonState
from .rectangle import PerforatedRectangleState
from .square import PerforatedSquareState
from .star import PerforatedStarState
from .triangle import PerforatedTriangleState

__all__ = [
    # Base class
    "PerforatedVertexState",
    # Shape helper classes (for specifying  vertex_loops )
    "Shape",
    "Circle",
    "Ellipse",
    "Rectangle",
    "Square",
    "Polygon",
    "Star",
    "Astroid",
    # Concrete perforated state classes
    "PerforatedCircleState",
    "PerforatedStarState",
    "PerforatedEllipseState",
    "PerforatedRectangleState",
    "PerforatedSquareState",
    "PerforatedPolygonState",
    "PerforatedTriangleState",
]
