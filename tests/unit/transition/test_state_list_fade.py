"""A state appearing in or vanishing from a list fades evenly, by its opacity alone."""

import pytest

from svan2d.core.color import Color
from svan2d.core.point2d import Point2D
from svan2d.primitive.state.circle import CircleState
from svan2d.primitive.state.state_collection import StateCollectionState
from svan2d.velement import VElement
from svan2d.vscene import VScene

KEPT = CircleState(radius=20, pos=Point2D(-60, 0))
EXTRA = CircleState(
    radius=30,
    pos=Point2D(60, 0),
    fill_color=Color("#FFFFFF"),
    stroke_color=Color("#FF0000"),
    stroke_width=4,
    opacity=0.8,
    fill_opacity=0.5,
    stroke_opacity=0.6,
)
ONE, TWO = StateCollectionState(states=[KEPT]), StateCollectionState(states=[KEPT, EXTRA])


def extra_at(start, end, t):
    states = VElement().keystates([start, end]).get_frame(t).states
    return next((s for s in states if s.radius == EXTRA.radius), None)


@pytest.mark.parametrize("t", [0.25, 0.5, 0.75])
def test_fades_by_opacity_alone(t):
    for state, share in [(extra_at(ONE, TWO, t), t), (extra_at(TWO, ONE, t), 1 - t)]:
        assert state.opacity == pytest.approx(0.8 * share)
        assert state.fill_opacity == 0.5
        assert state.stroke_opacity == 0.6


def test_absent_and_whole_at_the_ends():
    assert extra_at(ONE, TWO, 0.0) is None
    assert extra_at(ONE, TWO, 1.0) == EXTRA
    assert extra_at(TWO, ONE, 0.0) == EXTRA
    assert extra_at(TWO, ONE, 1.0) is None


def test_half_way_it_is_half_visible():
    skia = pytest.importorskip("skia")
    from svan2d.skia.scene import render_scene_to_image

    white = CircleState(radius=30, pos=Point2D(60, 0), fill_color=Color("#FFFFFF"))
    element = VElement().keystates([ONE, StateCollectionState(states=[KEPT, white])])
    scene = VScene(width=200, height=100, background=Color("#000000")).add_element(element)
    pixels = render_scene_to_image(scene, 0.5, 200, 100).toarray(
        colorType=skia.kRGBA_8888_ColorType
    )
    assert pixels[50, 160, 0] == pytest.approx(128, abs=2)
