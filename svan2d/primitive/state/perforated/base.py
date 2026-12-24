"""Base classes for perforated shapes - shapes with holes"""

from __future__ import annotations

from abc import ABC, abstractmethod
from dataclasses import dataclass, field
from typing import Any

from svan2d.core.color import Color
from svan2d.core.point2d import Point2D
from svan2d.primitive.registry import skia_renderer
from svan2d.primitive.state.base_vertex import VertexState
from svan2d.primitive.vertex import (
    VertexAstroid,
    VertexCircle,
    VertexContours,
    VertexEllipse,
    VertexLoop,
    VertexRectangle,
    VertexRegularPolygon,
    VertexSquare,
    VertexStar,
    rotate_vertices,
)

# ============================================================================
# Base Perforated State Class
# ============================================================================


@skia_renderer("svan2d.primitive.renderer.skia.base_vertex:VertexSkiaRenderer")
@dataclass(frozen=True)
class PerforatedVertexState(VertexState):
    """Base class for all perforated shapes (shapes with holes)

    Perforated shapes have an outer contour (defined by subclass) and
    zero or more vertex loops (specified via Shape objects).

    Subclasses implement _generate_outer_contour() to define their specific
    outer shape geometry (circle, star, ellipse, etc.).

    Visual attributes (fill_color, stroke_color, etc.) are inherited from
    VertexState and apply to the entire perforated shape uniformly.

    Args:
        holes: List of Shape objects specifying hole geometry and positions

    Example:
        PerforatedCircleState(
            radius=100,
            holes=[
                Circle(radius=20, pos=Point2D(-30, 0)),
                Star(outer_radius=15, inner_radius=7, num_points=5, pos=Point2D(30, 0)),
            ],
            fill_color=Color("#4ECDC4"),
            stroke_color=Color("#FFFFFF"),
        )
    """

    holes: list[Shape] = field(default_factory=list)

    holes_fill_color: Color | None = Color.NONE
    holes_fill_opacity: float | None = 0

    holes_stroke_color: Color | None = Color.NONE
    holes_stroke_opacity: float | None = None
    holes_stroke_width: float | None = None

    # Mark vertex loops as non-interpolatable (structural field)
    NON_INTERPOLATABLE_FIELDS = VertexState.NON_INTERPOLATABLE_FIELDS | {"holes"}

    def __post_init__(self):
        super().__post_init__()

        if self.holes_stroke_color is Color.NONE:
            self._set_field("holes_stroke_color", self.stroke_color)
        if self.holes_stroke_opacity is None:
            self._set_field("holes_stroke_opacity", self.stroke_opacity)
        if self.holes_stroke_width is None:
            self._set_field("holes_stroke_width", self.stroke_width)

    @abstractmethod
    def _generate_outer_contour(self) -> VertexLoop:
        """Generate the outer shape contour (subclasses implement this)

        Returns:
            VertexLoop for the outer shape, centered at origin (0, 0)
        """
        raise NotImplementedError

    def _generate_contours(self) -> VertexContours:
        """Generate perforated shape contours (outer + holes)

        Returns VertexContours with:
        - Outer: shape specified by subclass (counter-clockwise)
        - holes: list of shapes specified by vertex loops field (clockwise)
        """
        # Generate outer shape (counter-clockwise winding)
        outer = self._generate_outer_contour()

        # VertexContours winds the holes against the outer shape
        assert self._num_vertices is not None
        holes = [shape.outline(self._num_vertices) for shape in self.holes]

        return VertexContours(outer=outer, holes=holes)

    def get_renderer_class(self):
        """Get the primitive renderer for static/keystate rendering"""
        from svan2d.primitive.renderer.perforated_primitive import (
            PerforatedPrimitiveRenderer,
        )

        return PerforatedPrimitiveRenderer

    def get_vertex_renderer_class(self):
        """Get the vertex renderer for morphing transitions"""
        from svan2d.primitive.renderer.base_vertex import VertexRenderer

        return VertexRenderer


# ============================================================================
# Shape Helper Classes - for specifying hole geometry and position
# ============================================================================


@dataclass(frozen=True)
class Shape(ABC):
    """Base class for shape specifications (used for holes)

    Shapes specify geometry and position but not visual attributes.
    Visual attributes (fill, stroke, etc.) come from the parent PerforatedXState.

    A shape of your own says in _generate_outline what it looks like. It works
    like the others then; SVG at rest is drawn from the outline as well.

    Args:
        pos: Position relative to the element's center, y up (default: the center)
        rotation: Rotation in degrees (clockwise)
    """

    pos: Point2D | None = None
    rotation: float = 0
    stroke_opacity: float = 0.5

    def __post_init__(self) -> None:
        if self.pos is None:
            self._set_field("pos", Point2D(0, 0))

    def _set_field(self, name: str, value: Any) -> None:
        """Helper to set attributes in frozen dataclass during __post_init__"""
        object.__setattr__(self, name, value)

    @abstractmethod
    def _generate_outline(self, num_vertices: int) -> VertexLoop:
        """The outline around (0, 0), without rotation and pos

        Must have exactly num_vertices vertices, the last one equal to the
        first, in SVG coordinates (y down).
        """
        raise NotImplementedError

    def outline(self, num_vertices: int) -> VertexLoop:
        """The outline where the shape is: turned about its center, moved to pos"""
        assert self.pos is not None
        loop = self._generate_outline(num_vertices)
        # Vertices are in SVG coordinates (Y-down), pos is Y-up
        dx, dy = self.pos.x, -self.pos.y
        return VertexLoop(
            [
                Point2D(v.x + dx, v.y + dy)
                for v in rotate_vertices(loop.vertices, self.rotation)
            ],
            closed=loop.closed,
        )

    @property
    def x(self) -> float:
        """X position (from pos.x)"""
        assert self.pos is not None
        return self.pos.x

    @property
    def y(self) -> float:
        """Y position (from pos.y)"""
        assert self.pos is not None
        return self.pos.y


@dataclass(frozen=True)
class Circle(Shape):
    """Circular shape specification

    Args:
        radius: Circle radius
        pos: Position relative to the element's center, y up (default: the center)
        rotation: Rotation in degrees (has no visual effect for circles)
    """

    radius: float = 10

    def _generate_outline(self, num_vertices: int) -> VertexLoop:
        # Rotation has no visual effect: start_angle takes back what outline() turns
        return VertexCircle(
            radius=self.radius, num_vertices=num_vertices, start_angle=-self.rotation
        )


@dataclass(frozen=True)
class Ellipse(Shape):
    """Elliptical shape specification

    Args:
        rx: Horizontal radius (semi-major axis)
        ry: Vertical radius (semi-minor axis)
        pos: Position relative to the element's center, y up (default: the center)
        rotation: Rotation in degrees
    """

    rx: float = 10
    ry: float = 10

    def _generate_outline(self, num_vertices: int) -> VertexLoop:
        return VertexEllipse(rx=self.rx, ry=self.ry, num_vertices=num_vertices)


@dataclass(frozen=True)
class Rectangle(Shape):
    """Rectangular shape specification

    Args:
        width: Rectangle width
        height: Rectangle height
        pos: Position relative to the element's center, y up (default: the center)
        rotation: Rotation in degrees
    """

    width: float = 20
    height: float = 20

    def _generate_outline(self, num_vertices: int) -> VertexLoop:
        return VertexRectangle(
            width=self.width, height=self.height, num_vertices=num_vertices
        )


@dataclass(frozen=True)
class Square(Shape):
    """Rectangular shape specification

    Args:
        size: Square width and height
        pos: Position relative to the element's center, y up (default: the center)
        rotation: Rotation in degrees
    """

    size: float = 20

    def _generate_outline(self, num_vertices: int) -> VertexLoop:
        return VertexSquare(size=self.size, num_vertices=num_vertices)


@dataclass(frozen=True)
class Polygon(Shape):
    """Regular polygon shape specification

    Args:
        num_sides: Number of sides (3 = triangle, 5 = pentagon, etc.)
        radius: Radius of circumscribed circle
        pos: Position relative to the element's center, y up (default: the center)
        rotation: Rotation in degrees
    """

    num_sides: int = 5
    radius: float = 10

    def __post_init__(self) -> None:
        """Validate number of sides"""
        super().__post_init__()
        if self.num_sides < 3:
            raise ValueError(
                f"Polygon must have at least 3 sides, got {self.num_sides}"
            )

    def _generate_outline(self, num_vertices: int) -> VertexLoop:
        return VertexRegularPolygon(
            size=self.radius, num_sides=self.num_sides, num_vertices=num_vertices
        )


@dataclass(frozen=True)
class Star(Shape):
    """Star shape specification

    Args:
        num_points: Number of star points
        outer_radius: Radius of outer points
        inner_radius: Radius of inner points
        pos: Position relative to the element's center, y up (default: the center)
        rotation: Rotation in degrees
    """

    num_points: int = 5
    outer_radius: float = 10
    inner_radius: float = 5

    def __post_init__(self) -> None:
        """Validate star parameters"""
        super().__post_init__()
        if self.num_points < 3:
            raise ValueError(f"Star must have at least 3 points, got {self.num_points}")
        if self.inner_radius >= self.outer_radius:
            raise ValueError(
                f"inner_radius ({self.inner_radius}) must be less than "
                f"outer_radius ({self.outer_radius})"
            )

    def _generate_outline(self, num_vertices: int) -> VertexLoop:
        return VertexStar(
            outer_radius=self.outer_radius,
            inner_radius=self.inner_radius,
            num_points=self.num_points,
            num_vertices=num_vertices,
        )


@dataclass(frozen=True)
class Astroid(Shape):
    """Astroid shape specification (star-like with curved indentations)

    Args:
        radius: Radius of the astroid
        num_cusps: Number of cusps (pointed tips)
        curvature: How much the sides curve inward (0.0-1.0, where 1.0 is maximum curve)
        pos: Position relative to the element's center, y up (default: the center)
        rotation: Rotation in degrees
    """

    radius: float = 50
    num_cusps: int = 4
    curvature: float = 0.7

    def __post_init__(self) -> None:
        """Validate astroid parameters"""
        super().__post_init__()
        if self.num_cusps < 3:
            raise ValueError(
                f"Astroid must have at least 3 cusps, got {self.num_cusps}"
            )
        if not 0.0 <= self.curvature <= 1.0:
            raise ValueError(
                f"curvature must be between 0.0 and 1.0, got {self.curvature}"
            )

    def _generate_outline(self, num_vertices: int) -> VertexLoop:
        return VertexAstroid(
            radius=self.radius,
            num_cusps=self.num_cusps,
            curvature=self.curvature,
            num_vertices=num_vertices,
        )
