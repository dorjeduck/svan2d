"""Point state for explicit shape disappearance/appearance"""

from dataclasses import dataclass

from svan2d.core.point2d import Point2D
from svan2d.primitive.registry import renderer, skia_renderer
from svan2d.primitive.renderer.point import PointRenderer
from svan2d.primitive.vertex.vertex_contours import VertexContours
from svan2d.primitive.vertex.vertex_point import VertexPoint

from .base_vertex import VertexState


@skia_renderer("svan2d.primitive.renderer.skia.base_vertex:VertexSkiaRenderer")
@renderer(PointRenderer)
@dataclass(frozen=True)
class PointState(VertexState):
    """A degenerate state representing a single point

    Used to explicitly control where shapes disappear to or appear from
    during M→N morphing transitions. Unlike implicit zero-states, PointState
    gives users full control over:
    - Exact disappearance location (x, y)
    - Opacity behavior during transition
    - Visual representation (nothing rendered at t=1.0)

    During morphing, shapes smoothly collapse to (or expand from) the point
    location. The opacity can be set to 0.0 for fade-out effects, or 1.0
    to maintain visibility until the final moment.

    Examples:
        # Shape fades out while moving to point
        VElement(keystates=[
            CircleState(Point2D(), radius=50),
            PointState(pos=Point2D(100, 0), y=50, opacity=0.0)
        ])

        # Shape stays visible then pops at point
        VElement(keystates=[
            CircleState(Point2D(), radius=50),
            PointState(pos=Point2D(100, 0), y=50, opacity=1.0)
        ])

        # Multiple states converge to one point
        VElement(keystates=[
            ShapeCollectionState(states=[c1, c2, c3]),
            ShapeCollectionState(states=[PointState(x=0, y=0)])
        ])

    Attributes:
        x: X coordinate of the point
        y: Y coordinate of the point
        opacity: Opacity at the point (0.0 = fade out, 1.0 = visible until end)
    """

    def _generate_contours(self) -> VertexContours:
        """Generate degenerate contour (all vertices at same point)"""
        assert self._num_vertices is not None
        point = VertexPoint(center=Point2D(), num_vertices=self._num_vertices)
        return VertexContours(outer=point, holes=None)
