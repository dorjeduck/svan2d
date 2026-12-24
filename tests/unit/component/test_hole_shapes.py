"""A hole shape gives its own outline, so that a new one is one class."""

import math
import re
from dataclasses import dataclass, replace

import drawsvg as dw
import pytest

from svan2d.core import Color, Point2D
from svan2d.primitive.renderer.perforated_primitive import PerforatedPrimitiveRenderer
from svan2d.primitive.state.perforated import (
    Astroid,
    Circle,
    Ellipse,
    PerforatedCircleState,
    PerforatedSquareState,
    Polygon,
    Rectangle,
    Shape,
    Square,
    Star,
)
from svan2d.primitive.vertex import VertexLoop
from svan2d.velement import VElement
from svan2d.vscene import VScene

SHAPES = [
    Circle(radius=12),
    Ellipse(rx=20, ry=8),
    Rectangle(width=30, height=12),
    Square(size=18),
    Polygon(num_sides=3, radius=15),
    Star(outer_radius=18, inner_radius=7),
    Astroid(radius=20),
]


@dataclass(frozen=True)
class Diamond(Shape):
    """A shape that svan2d doesn't know."""

    size: float = 10

    def _generate_outline(self, num_vertices):
        corners = [(1, 0), (0, 1), (-1, 0), (0, -1), (1, 0)]
        per_side = (num_vertices - 1) / 4
        points = []
        for i in range(num_vertices):
            side = min(int(i / per_side), 3)
            t = i / per_side - side
            (x1, y1), (x2, y2) = corners[side], corners[side + 1]
            points.append(
                Point2D(
                    self.size * (x1 + t * (x2 - x1)), self.size * (y1 + t * (y2 - y1))
                )
            )
        return VertexLoop(points)


def by_name(shape):
    return type(shape).__name__


@pytest.mark.parametrize("shape", [*SHAPES[1:], Diamond()], ids=by_name)
@pytest.mark.parametrize("rotation", [0, 30, -90])
def test_outline_is_turned_about_the_center_and_moved(shape, rotation):
    at_rest = shape.outline(65).vertices
    placed = replace(shape, rotation=rotation, pos=Point2D(30, 10)).outline(65).vertices

    # Points have y down, rotation is counter-clockwise, pos has y up
    turn = math.radians(-rotation)
    cos, sin = math.cos(turn), math.sin(turn)
    assert len(placed) == len(at_rest) == 65
    for before, after in zip(at_rest, placed):
        assert after.x == pytest.approx(before.x * cos - before.y * sin + 30)
        assert after.y == pytest.approx(before.x * sin + before.y * cos - 10)


def test_rotation_has_no_effect_on_a_circle():
    placed = Circle(radius=12, pos=Point2D(30, 10)).outline(65).vertices
    turned = Circle(radius=12, pos=Point2D(30, 10), rotation=50).outline(65).vertices
    for before, after in zip(placed, turned):
        assert (after.x, after.y) == (pytest.approx(before.x), pytest.approx(before.y))


@pytest.mark.parametrize("shape", SHAPES, ids=by_name)
def test_outline_lies_around_the_center(shape):
    center = shape.outline(257).centroid()
    assert (center.x, center.y) == (pytest.approx(0, abs=0.1), pytest.approx(0, abs=0.1))


def numbers(path):
    return [float(n) for n in re.findall(r"-?\d+\.?\d*(?:e-?\d+)?", path.args["d"])]


@pytest.mark.parametrize("shape", SHAPES, ids=by_name)
def test_known_shapes_are_drawn_exactly_not_point_by_point(shape):
    path = dw.Path()
    PerforatedPrimitiveRenderer()._add_shape_to_path(shape, path, 65)
    assert 0 < len(numbers(path)) < 50


def test_a_shape_the_renderer_does_not_know_is_drawn_from_its_outline():
    path = dw.Path()
    hole = Diamond(size=8, pos=Point2D(20, 0))
    PerforatedPrimitiveRenderer()._add_shape_to_path(hole, path, 65)
    xs = numbers(path)[::2]
    assert (min(xs), max(xs)) == (pytest.approx(12), pytest.approx(28))


def test_a_new_shape_works_at_rest_and_in_a_morph():
    start = PerforatedCircleState(
        radius=60, holes=[Diamond(size=8, pos=Point2D(20, 0))], fill_color=Color("#F00")
    )
    end = PerforatedSquareState(size=90, holes=[Circle(radius=20)])
    scene = VScene(width=200, height=200).add_element(
        VElement().keystates([start, end])
    )
    assert "<path" in scene.to_svg(frame_time=0.0)
    halfway = scene.elements[0].get_frame(0.5)
    assert len(halfway.get_contours().holes) == 1
    assert "<path" in scene.to_svg(frame_time=0.5)


def test_a_shape_without_an_outline_cannot_be_made():
    @dataclass(frozen=True)
    class Nothing(Shape):
        pass

    with pytest.raises(TypeError, match="_generate_outline"):
        Nothing()


@pytest.mark.parametrize("shape", SHAPES, ids=by_name)
def test_holes_run_against_the_outer_outline(shape):
    def area(loop):
        points = loop.vertices
        return sum(
            p.x * q.y - q.x * p.y for p, q in zip(points, points[1:] + points[:1])
        )

    contours = PerforatedCircleState(radius=60, holes=[shape]).get_contours()
    assert area(contours.outer) * area(contours.holes[0]) < 0
