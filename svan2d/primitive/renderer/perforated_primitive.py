"""Perforated primitive renderer - SVG primitive-based for static/keystate rendering"""

from __future__ import annotations

import math
from functools import singledispatchmethod

import drawsvg as dw

from svan2d.core.color import Color
from svan2d.core.point2d import Point2D

from ..state.perforated.base import (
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
from .base import Renderer


def _center(shape: Shape) -> Point2D:
    """Where the shape is, in SVG coordinates (y down)"""
    assert shape.pos is not None
    return Point2D(shape.pos.x, -shape.pos.y)


class PerforatedPrimitiveRenderer(Renderer):
    """Renderer for perforated shape elements using SVG primitives

    Works with all PerforatedXState classes (PerforatedCircle, PerforatedStar, etc.)
    by converting their vertex-based outer contours to SVG paths.

    Uses evenodd fill-rule with SVG paths for clean, high-quality rendering.
    Renders any outer shape with multiple vertex loops of any shape at different
    positions, sizes, and rotations.

    This is used for static rendering and at keystate endpoints (t=0, t=1).
    During morphing (0 < t < 1), the VertexRenderer is used instead to enable
    smooth transitions between different shapes.
    """

    def _render_core(  # type: ignore[override]
        self, state: "PerforatedVertexState", drawing: dw.Drawing | None = None
    ) -> dw.Group:
        """Render perforated shape using SVG path primitives with evenodd fill-rule"""

        group = dw.Group()

        # Get stroke values with defaults for Optional fields
        stroke_width = state.stroke_width or 0
        stroke_opacity = state.stroke_opacity or 0
        holes_stroke_width = state.holes_stroke_width or 0
        holes_stroke_opacity = state.holes_stroke_opacity or 0
        holes_fill_opacity = state.holes_fill_opacity or 0

        # Create a path that defines the perforated shape using even-odd fill rule
        fill_path = dw.Path(
            fill=state.fill_color.to_rgb_string() if state.fill_color else "none",
            fill_opacity=state.fill_opacity,
            fill_rule="evenodd",
            stroke="none",
        )

        outer_stroke_path = dw.Path(
            fill="none",
            stroke=(
                state.stroke_color.to_rgb_string()
                if state.stroke_color and stroke_width > 0
                else "none"
            ),
            stroke_width=(
                stroke_width
                if state.stroke_color and stroke_width > 0
                else 0
            ),
            stroke_opacity=(
                stroke_opacity
                if state.stroke_color and stroke_width > 0
                else 0
            ),
            stroke_linejoin="round",
            stroke_linecap="round",
        )

        hole_stroke_path = dw.Path(
            fill=(
                state.holes_fill_color.to_rgb_string()
                if state.holes_fill_color
                else "none"
            ),
            fill_opacity=holes_fill_opacity,
            stroke=(
                state.holes_stroke_color.to_rgb_string()
                if state.holes_stroke_color
                and holes_stroke_width > 0
                else "none"
            ),
            stroke_width=(
                holes_stroke_width
                if state.holes_stroke_color
                and holes_stroke_width > 0
                else 0
            ),
            stroke_opacity=(
                holes_stroke_opacity
                if state.holes_stroke_color
                and holes_stroke_width > 0
                else 0
            ),
            stroke_linejoin="round",
            stroke_linecap="round",
        )

        # Draw outer shape (clockwise for outer boundary)
        # Get the outer contour from the state's _generate_outer_contour() method
        outer_contour = state._generate_outer_contour()

        self._add_vertex_loop_to_path(fill_path, outer_contour.vertices, clockwise=True)

        # Draw hole shapes (counter-clockwise - creates vertex loops due to even-odd rule)
        for hole_shape in state.holes:
            self._add_shape_to_path(
                hole_shape, fill_path, state._num_vertices, clockwise=False
            )

        group.append(fill_path)

        if stroke_width > 0 and stroke_opacity > 0:
            self._add_vertex_loop_to_path(outer_stroke_path, outer_contour.vertices)
            group.append(outer_stroke_path)

        if (
            holes_stroke_width > 0
            and holes_stroke_opacity > 0
        ) or (
            state.holes_fill_color != Color.NONE
            and holes_fill_opacity > 0
        ):
            for hole_shape in state.holes:
                self._add_shape_to_path(
                    hole_shape, hole_stroke_path, state._num_vertices
                )
            group.append(hole_stroke_path)

        return group

    def _add_vertex_loop_to_path(
        self, path: dw.Path, vertices: list, clockwise: bool = True
    ):
        """Add a vertex loop to the path

        Args:
            path: The path to add vertices to
            vertices: List of Point2D objects
            clockwise: If True, draw clockwise; if False, reverse order
        """
        if not vertices or len(vertices) < 2:
            return

        verts = list(vertices)
        if not clockwise:
            verts = verts[::-1]

        # Start at first vertex
        path.M(verts[0].x, verts[0].y)

        # Draw lines to remaining vertices
        for vertex in verts[
            1:-1
        ]:  # Skip last vertex (should equal first for closed loop)
            path.L(vertex.x, vertex.y)

        path.Z()

    @singledispatchmethod
    def _add_shape_to_path(
        self,
        shape: Shape,
        path: dw.Path,
        num_vertices: int,
        clockwise: bool = True,
    ):
        """Add a hole shape to the path

        The shapes below are drawn exactly, with arcs and curves. Any other is
        drawn from its outline.

        Args:
            shape: Shape object (Circle, Ellipse, Rectangle, etc.)
            path: The path to add the shape to
            num_vertices: Number of vertices of an outline
            clockwise: If True, draw clockwise; if False, draw counter-clockwise
        """
        self._add_vertex_loop_to_path(
            path, shape.outline(num_vertices).vertices, clockwise
        )

    @_add_shape_to_path.register(Circle)
    def _add_circle(
        self,
        shape: Circle,
        path: dw.Path,
        num_vertices: int,
        clockwise: bool = True,
    ):
        """Add a circle to path using arc commands"""
        center, radius = _center(shape), shape.radius
        path.M(center.x + radius, center.y)
        sweep_flag = 1 if clockwise else 0
        path.A(radius, radius, 0, 0, sweep_flag, center.x - radius, center.y)
        path.A(radius, radius, 0, 0, sweep_flag, center.x + radius, center.y)
        path.Z()

    @_add_shape_to_path.register(Square)
    def _add_square(
        self,
        shape: Square,
        path: dw.Path,
        num_vertices: int,
        clockwise: bool = True,
    ):
        """Add a square to path"""
        self._add_box(path, shape, shape.size, shape.size, clockwise)

    @_add_shape_to_path.register(Rectangle)
    def _add_rectangle(
        self,
        shape: Rectangle,
        path: dw.Path,
        num_vertices: int,
        clockwise: bool = True,
    ):
        """Add a rectangle to path"""
        self._add_box(path, shape, shape.width, shape.height, clockwise)

    def _add_box(
        self, path: dw.Path, shape: Shape, width: float, height: float, clockwise: bool
    ):
        """Add a shape with four right angles to path"""
        center, rotation = _center(shape), shape.rotation
        half_w, half_h = width / 2, height / 2
        corners = [
            (-half_w, -half_h),
            (half_w, -half_h),
            (half_w, half_h),
            (-half_w, half_h),
        ]

        # Apply rotation if specified; negate angle for CCW user convention in SVG Y-down
        if rotation != 0:
            angle_rad = math.radians(-rotation)
            cos_a, sin_a = math.cos(angle_rad), math.sin(angle_rad)
            corners = [
                (x * cos_a - y * sin_a + center.x, x * sin_a + y * cos_a + center.y)
                for x, y in corners
            ]
        else:
            corners = [(x + center.x, y + center.y) for x, y in corners]

        # Draw rectangle
        if not clockwise:
            corners = corners[::-1]  # Reverse for counter-clockwise

        path.M(corners[0][0], corners[0][1])
        for corner in corners[1:]:
            path.L(corner[0], corner[1])
        path.Z()

    @_add_shape_to_path.register(Ellipse)
    def _add_ellipse(
        self,
        shape: Ellipse,
        path: dw.Path,
        num_vertices: int,
        clockwise: bool = True,
    ):
        """Add an ellipse to path using arc commands"""
        center, rx, ry = _center(shape), shape.rx, shape.ry
        # From one end of the rx axis to the other and back; negate angle for
        # CCW user convention in SVG Y-down
        angle_rad = math.radians(-shape.rotation)
        dx, dy = rx * math.cos(angle_rad), rx * math.sin(angle_rad)
        sweep_flag = 1 if clockwise else 0
        path.M(center.x + dx, center.y + dy)
        path.A(rx, ry, -shape.rotation, 0, sweep_flag, center.x - dx, center.y - dy)
        path.A(rx, ry, -shape.rotation, 0, sweep_flag, center.x + dx, center.y + dy)
        path.Z()

    @_add_shape_to_path.register(Polygon)
    def _add_polygon(
        self,
        shape: Polygon,
        path: dw.Path,
        num_vertices: int,
        clockwise: bool = True,
    ):
        """Add a regular polygon to path"""
        center, num_sides = _center(shape), shape.num_sides
        corners = []
        for i in range(num_sides):
            # 0° = East, CCW positive; negate y for SVG Y-down
            angle = math.radians(i * (360 / num_sides) - shape.rotation)
            x = center.x + shape.radius * math.cos(angle)
            y = center.y + shape.radius * math.sin(angle)
            corners.append(Point2D(x, y))

        if not clockwise:
            corners = corners[::-1]

        path.M(corners[0].x, corners[0].y)
        for corner in corners[1:]:
            path.L(corner.x, corner.y)
        path.Z()

    @_add_shape_to_path.register(Star)
    def _add_star(
        self,
        shape: Star,
        path: dw.Path,
        num_vertices: int,
        clockwise: bool = True,
    ):
        """Add a star to path with alternating outer and inner vertices"""
        center, num_points = _center(shape), shape.num_points
        corners = []
        for i in range(num_points * 2):
            # 0° = East, CCW positive; negate rotation for SVG Y-down convention
            angle = math.radians(i * (360 / (num_points * 2)) - shape.rotation)
            # Alternate between outer and inner radius
            radius = shape.outer_radius if i % 2 == 0 else shape.inner_radius
            x = center.x + radius * math.cos(angle)
            y = center.y + radius * math.sin(angle)
            corners.append(Point2D(x, y))

        if not clockwise:
            corners = corners[::-1]

        path.M(corners[0].x, corners[0].y)
        for corner in corners[1:]:
            path.L(corner.x, corner.y)
        path.Z()

    @_add_shape_to_path.register(Astroid)
    def _add_astroid(
        self,
        shape: Astroid,
        path: dw.Path,
        num_vertices: int,
        clockwise: bool = True,
    ):
        """Add an astroid to path using quadratic Bezier curves"""
        center, num_cusps = _center(shape), shape.num_cusps
        # Calculate cusp positions (the pointed tips)
        cusps = []
        for i in range(num_cusps):
            # 0° = East, CCW positive; negate rotation for SVG Y-down convention
            angle = math.radians(i * (360 / num_cusps) - shape.rotation)
            x = center.x + shape.radius * math.cos(angle)
            y = center.y + shape.radius * math.sin(angle)
            cusps.append(Point2D(x, y))

        if not clockwise:
            cusps = cusps[::-1]

        # Start at first cusp
        path.M(cusps[0].x, cusps[0].y)

        # Draw curves connecting cusps
        for i in range(num_cusps):
            start_cusp = cusps[i]
            end_cusp = cusps[(i + 1) % num_cusps]

            # Calculate control point for inward-bending curve
            mid_x = (start_cusp.x + end_cusp.x) / 2
            mid_y = (start_cusp.y + end_cusp.y) / 2

            # Pull control point toward center based on curvature
            control_x = mid_x + (center.x - mid_x) * shape.curvature
            control_y = mid_y + (center.y - mid_y) * shape.curvature

            # Draw quadratic Bezier curve to next cusp
            path.Q(control_x, control_y, end_cusp.x, end_cusp.y)

        path.Z()
