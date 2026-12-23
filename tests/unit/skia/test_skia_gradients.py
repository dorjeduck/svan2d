"""Gradients drawn by Skia, compared with resvg drawing the SVG."""

from dataclasses import replace

import pytest

np = pytest.importorskip("numpy")
skia = pytest.importorskip("skia")
pytest.importorskip("resvg_py")

from svan2d.converter.resvg_svg_converter import ResvgSvgConverter
from svan2d.converter.skia_svg_converter import SkiaSvgConverter
from svan2d.core import Color
from svan2d.core.point2d import Point2D
from svan2d.primitive.effect.gradient import (
    Gradient,
    GradientStop,
    LinearGradient,
    RadialGradient,
)
from svan2d.primitive.state.arc import ArcState
from svan2d.primitive.state.astroid import AstroidState
from svan2d.primitive.state.circle import CircleState
from svan2d.primitive.state.ellipse import EllipseState
from svan2d.primitive.state.heart import HeartState
from svan2d.primitive.state.line import LineState
from svan2d.primitive.state.path import PathState
from svan2d.primitive.state.path_band import PathBandState
from svan2d.primitive.state.polygon import PolygonState
from svan2d.primitive.state.rectangle import RectangleState
from svan2d.primitive.state.ring import RingState
from svan2d.primitive.state.star import StarState
from svan2d.primitive.state.text import TextState
from svan2d.primitive.state.triangle import TriangleState
from svan2d.skia import check_scene
from svan2d.velement import VElement
from svan2d.vscene import VScene

SIZE = 200
# Four colours and an uneven step: a mixed-up direction or offset shows
STOPS = (
    GradientStop(0.0, Color("#ff0000")),
    GradientStop(0.3, Color("#ffff00")),
    GradientStop(0.6, Color("#00ff00"), 0.5),
    GradientStop(1.0, Color("#0000ff")),
)
LINEAR = LinearGradient(start=Point2D(-50, -30), end=Point2D(40, 60), stops=STOPS)
RADIAL = RadialGradient(center=Point2D(15, -20), r=70, stops=STOPS)


def _pixels(converter, element, tmp_path, t):
    scene = VScene(width=SIZE, height=SIZE, background=Color("#102030"))
    scene = scene.add_element(element)
    if converter is SkiaSvgConverter:
        assert check_scene(scene) == []
    out = str(tmp_path / f"{converter.__name__}.png")
    result = converter()._convert_to_png(scene, out, t, SIZE, SIZE)
    assert result["success"], result
    return skia.Image.open(out).toarray(colorType=skia.kRGBA_8888_ColorType).astype(int)


def assert_matches_resvg(element, tmp_path, t=0.0, tolerance=12, share=0.01):
    got = _pixels(SkiaSvgConverter, element, tmp_path, t)
    want = _pixels(ResvgSvgConverter, element, tmp_path, t)
    differing = (np.abs(got - want).max(axis=2) > tolerance).mean()
    assert differing < share, f"{differing:.3%} of pixels differ from resvg"
    # Something of every end of the gradient must show, or the match proves little
    assert len(np.unique(want.reshape(-1, 4), axis=0)) > 50


SHAPES = {
    "circle": CircleState(radius=70),
    "ellipse": EllipseState(rx=80, ry=50),
    "rectangle": RectangleState(width=150, height=110, corner_radius=20),
    "star": StarState(outer_radius=85, inner_radius=45),
    "polygon": PolygonState(size=80, num_sides=5),
    "triangle": TriangleState(size=80),
    "ring": RingState(outer_radius=80, inner_radius=40),
    "astroid": AstroidState(radius=85),
    # Drawn from its contours, having no Skia renderer of its own
    "heart": HeartState(size=140),
    "path": PathState(data="M -70 -60 L 70 -40 L 50 70 L -60 50 Z"),
}


@pytest.mark.integration
@pytest.mark.parametrize("gradient", [LINEAR, RADIAL], ids=["linear", "radial"])
@pytest.mark.parametrize("name", SHAPES)
def test_fill(tmp_path, name, gradient):
    # The gradient turns and moves with its shape; fill_opacity is a colour's
    state = replace(
        SHAPES[name], fill_gradient=gradient, fill_opacity=0.3,
        pos=Point2D(8, -6), rotation=20,
    )
    assert_matches_resvg(VElement(state=state), tmp_path)


@pytest.mark.integration
@pytest.mark.parametrize("gradient", [LINEAR, RADIAL], ids=["linear", "radial"])
@pytest.mark.parametrize(
    "state",
    [
        CircleState(radius=60),
        RectangleState(width=130, height=100),
        LineState(length=170, rotation=30),
        ArcState(radius=65, start_angle=0, end_angle=200),
        PathState(data="M -70 -60 L 70 -40 L 50 70"),
        HeartState(size=130),
    ],
    ids=lambda s: type(s).__name__,
)
def test_stroke(tmp_path, state, gradient):
    state = replace(
        state, fill_color=Color.NONE, stroke_gradient=gradient, stroke_width=20,
        stroke_opacity=0.3,
    )
    assert_matches_resvg(VElement(state=state), tmp_path)


@pytest.mark.integration
def test_a_stroke_without_width_draws_nothing(tmp_path):
    state = CircleState(
        radius=60, fill_gradient=LINEAR, stroke_gradient=RADIAL, stroke_width=0
    )
    assert_matches_resvg(VElement(state=state), tmp_path)


def _installed_font():
    # For a font that is missing, Skia and resvg each take a different one
    fonts = skia.FontMgr.RefDefault()
    installed = {fonts.getFamilyName(i) for i in range(fonts.countFamilies())}
    for family in ("Helvetica", "DejaVu Sans", "Liberation Sans"):
        if family in installed:
            return family
    pytest.skip("none of the fonts this test knows is installed")


@pytest.mark.integration
def test_text(tmp_path):
    state = TextState(
        text="Moon", font_family=_installed_font(), font_size=70, fill_gradient=LINEAR
    )
    assert_matches_resvg(VElement(state=state), tmp_path, share=0.03)


@pytest.mark.integration
@pytest.mark.parametrize("t", [0.0, 0.35, 0.7, 1.0])
def test_between_keystates_and_through_a_morph(tmp_path, t):
    other = LinearGradient(start=Point2D(60, 0), end=Point2D(-60, 0), stops=STOPS)
    circle = CircleState(radius=70, fill_gradient=LINEAR)
    assert_matches_resvg(
        VElement().keystates([circle, replace(circle, fill_gradient=other)]), tmp_path, t
    )
    star = StarState(outer_radius=85, inner_radius=45, fill_gradient=other)
    assert_matches_resvg(VElement().keystates([circle, star]), tmp_path, t)


@pytest.mark.integration
@pytest.mark.parametrize("gradient_kind", ["linear", "radial"])
def test_a_gradient_of_no_length(tmp_path, gradient_kind):
    # SVG paints the last colour everywhere; a stop before the last one it follows
    flat = LinearGradient(start=Point2D(5, 5), end=Point2D(5, 5), stops=STOPS)
    unordered = RadialGradient(
        center=Point2D(0, 0), r=60,
        stops=(STOPS[0], GradientStop(0.7, Color("#00ff00")), GradientStop(0.4, Color("#0000ff"))),
    )
    gradient = flat if gradient_kind == "linear" else unordered
    element = VElement(state=CircleState(radius=60, fill_gradient=gradient))
    got = _pixels(SkiaSvgConverter, element, tmp_path, 0.0)
    want = _pixels(ResvgSvgConverter, element, tmp_path, 0.0)
    assert (np.abs(got - want).max(axis=2) > 12).mean() < 0.01


SEGMENTS = tuple(
    (Point2D(-80, y), Point2D(80, y + 30)) for y in (-80, -40, 0, 40)
)


@pytest.mark.integration
@pytest.mark.parametrize(
    "extra",
    [
        {},
        {"stroke_opacity": 0.4},
        {"stroke_opacities": (1.0, 0.3, 0.6, 1.0), "stroke_widths": (4, 8, 12, 16)},
        {"stroke_color": Color.NONE, "stroke_widths": (4, 8, 12, 16)},
        {"stroke_gradients": None, "stroke_gradient": LINEAR, "stroke_opacity": 0.4},
        {"stroke_gradients": None, "stroke_gradient": LINEAR,
         "stroke_colors": (Color("#ff00ff"), Color.NONE, Color("#00ffff"), Color.NONE)},
    ],
    ids=["shared", "opacity", "per-segment", "no-colour", "one-for-all", "colours-over-it"],
)
def test_path_band(tmp_path, extra):
    # A gradient for the first two and the last segment, the third keeps its colour
    state = PathBandState(
        segments=SEGMENTS, stroke_width=10, stroke_color=Color("#ff8000"),
        stroke_gradients=(LINEAR, RADIAL, None, LINEAR),
    )
    # The long slanted edges are smoothed a little differently, hence the tolerance
    assert_matches_resvg(
        VElement(state=replace(state, **extra)), tmp_path, tolerance=40
    )


def test_check_scene_reports_a_gradient_it_does_not_know():
    class Unknown(Gradient):
        def to_drawsvg(self):
            raise NotImplementedError

        def interpolate(self, other, t):
            return self

    scene = VScene(width=SIZE, height=SIZE)
    known = scene.add_element(VElement(state=CircleState(fill_gradient=LINEAR)))
    unknown = scene.add_element(VElement(state=CircleState(fill_gradient=Unknown())))
    assert check_scene(known) == []
    assert check_scene(unknown) == ["CircleState: gradient Unknown"]
