"""Perforated triangle state - triangle with holes"""

from __future__ import annotations

from dataclasses import dataclass

from svan2d.core.point2d import Point2D
from svan2d.primitive.vertex import VertexLoop, VertexTriangle

from .base import PerforatedVertexState


@dataclass(frozen=True)
class PerforatedTriangleState(PerforatedVertexState):
    """Triangle with holes

    A triangular outer shape with zero or more vertex loops of arbitrary shapes.

    Args:
        size: Size of the triangle (distance from center to vertices)
        holes: List of Shape objects specifying hole geometry and positions

    Example:
        PerforatedTriangleState(
            size=100,
            holes=[Circle(radius=20, pos=Point2D(0, 10))],
            fill_color=Color("#2ECC71"),
        )
    """

    size: float = 100

    def _generate_outer_contour(self) -> VertexLoop:
        """Generate triangular outer contour"""
        assert self._num_vertices is not None
        return VertexTriangle(
            center=Point2D(), size=self.size, num_vertices=self._num_vertices
        )
