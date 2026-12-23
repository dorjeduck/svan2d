"""Perforated shapes look the same held still and in the middle of a morph."""

import pytest

np = pytest.importorskip("numpy")
skia = pytest.importorskip("skia")
pytest.importorskip("resvg_py")

from svan2d.converter.resvg_svg_converter import ResvgSvgConverter
from svan2d.core import Color
from svan2d.core.point2d import Point2D
from svan2d.primitive.renderer.base_vertex import VertexRenderer
from svan2d.primitive.state.perforated import (
    Astroid,
    Circle,
    Ellipse,
    PerforatedCircleState,
    PerforatedPolygonState,
    PerforatedRectangleState,
    PerforatedStarState,
    PerforatedTriangleState,
    Polygon,
    Rectangle,
    Square,
    Star,
)
from svan2d.velement import VElement
from svan2d.vscene import VScene

RED = Color("#ff0000")
AT = Point2D(20, 45)  # right of the middle and above it

HOLES = {
    "circle": Circle(radius=20, pos=AT),
    "ellipse": Ellipse(rx=25, ry=10, pos=AT, rotation=30),
    "rectangle": Rectangle(width=40, height=16, pos=AT, rotation=30),
    "square": Square(size=30, pos=AT, rotation=20),
    "polygon": Polygon(num_sides=3, radius=22, pos=AT, rotation=10),
    "star": Star(num_points=5, outer_radius=25, inner_radius=12, pos=AT, rotation=10),
    "astroid": Astroid(radius=28, num_cusps=4, pos=AT, rotation=15),
}


def _red(element, tmp_path):
    scene = VScene(width=300, height=300).add_element(element)
    out = str(tmp_path / "shape.png")
    result = ResvgSvgConverter()._convert_to_png(scene, out, 0.0, 300, 300)
    assert result["success"], result
    pixels = skia.Image.open(out).toarray(colorType=skia.kRGBA_8888_ColorType)
    return pixels[:, :, 3] > 128


def _both(state, tmp_path):
    still = _red(VElement(state=state), tmp_path)
    morphing = _red(VElement(renderer=VertexRenderer(), state=state), tmp_path)
    return still, morphing


@pytest.mark.parametrize("name", HOLES)
def test_holes(tmp_path, name):
    state = PerforatedCircleState(radius=120, holes=[HOLES[name]], fill_color=RED)
    still, morphing = _both(state, tmp_path)
    # The picture's middle is (150, 150) and up is up
    assert not still[150 - 45, 150 + 20], "the hole is where pos says"
    assert still[150 + 45, 150 + 20], "and nowhere else"
    assert (still != morphing).mean() < 0.004


@pytest.mark.parametrize(
    "state",
    [
        PerforatedStarState(outer_radius=120, inner_radius=70),
        PerforatedPolygonState(size=120, num_sides=5),
        PerforatedTriangleState(size=120),
        PerforatedRectangleState(width=240, height=200),
    ],
    ids=lambda s: type(s).__name__,
)
def test_outlines(tmp_path, state):
    from dataclasses import replace

    state = replace(state, holes=[Circle(radius=10, pos=Point2D(0, 20))], fill_color=RED)
    still, morphing = _both(state, tmp_path)
    assert (still != morphing).mean() < 0.004
