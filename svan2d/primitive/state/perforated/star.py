"""Perforated star state - star with holes"""

from __future__ import annotations

from dataclasses import dataclass

from svan2d.core.point2d import Point2D
from svan2d.primitive.vertex import VertexLoop, VertexStar

from .base import PerforatedVertexState


@dataclass(frozen=True)
class PerforatedStarState(PerforatedVertexState):
    """Star with holes

    A star-shaped outer contour with zero or more vertex loops of arbitrary shapes.

    Args:
        outer_radius: Distance from center to outer points (tips)
        inner_radius: Distance from center to inner points (valleys)
        num_points: Number of star points (minimum 3)
        holes: List of Shape objects specifying hole geometry and positions

    Example:
        PerforatedStarState(
            outer_radius=100,
            inner_radius=50,
            num_points=5,
            holes=[Circle(radius=20, pos=Point2D(0, 0))],
            fill_color=Color("#FFD700"),
        )
    """

    outer_radius: float = 100
    inner_radius: float = 50
    num_points: int = 5

    def _generate_outer_contour(self) -> VertexLoop:
        """Generate star outer contour"""
        assert self._num_vertices is not None
        return VertexStar(
            center=Point2D(0, 0),
            outer_radius=self.outer_radius,
            inner_radius=self.inner_radius,
            num_points=self.num_points,
            num_vertices=self._num_vertices,
        )
