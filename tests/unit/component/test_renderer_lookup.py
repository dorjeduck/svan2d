"""Which renderer draws a state: its own, or that of its nearest parent class."""

from dataclasses import dataclass

import drawsvg as dw
import pytest

from svan2d.core.color import Color
from svan2d.core.point2d import Point2D
from svan2d.primitive.registry import (
    get_renderer_class_for_state,
    get_renderer_instance_for_state,
    is_renderer_registered_for_state,
    renderer,
)
from svan2d.primitive.renderer.base_vertex import VertexRenderer
from svan2d.primitive.renderer.circle import CircleRenderer
from svan2d.primitive.state.base import State
from svan2d.primitive.state.base_vertex import VertexState
from svan2d.primitive.state.circle import CircleState
from svan2d.primitive.vertex import VertexCircle, VertexContours
from svan2d.velement import VElement
from svan2d.vscene import VScene

pytestmark = pytest.mark.unit


class BarRenderer(CircleRenderer):
    def _render_core(self, state, drawing=None):
        return dw.Rectangle(-40, -5, 80, 10, fill="#ffffff")


@dataclass(frozen=True)
class PlainSubclass(CircleState):
    pass


@renderer(lambda: BarRenderer)
@dataclass(frozen=True)
class BarState(CircleState):
    pass


@dataclass(frozen=True)
class BarSubclass(BarState):
    pass


@dataclass(frozen=True)
class OverridingState(CircleState):
    def get_renderer_class(self):
        return BarRenderer


@dataclass(frozen=True)
class ContourState(VertexState):
    """A shape that says only what its contours are."""

    def _generate_contours(self) -> VertexContours:
        assert self._num_vertices is not None
        return VertexContours(
            outer=VertexCircle(Point2D(0, 0), radius=30, num_vertices=self._num_vertices)
        )


@dataclass(frozen=True)
class UnknownState(State):
    pass


def _svg(state):
    scene = VScene(width=200, height=200).add_element(VElement(state=state))
    return scene.to_svg(log=False)


@pytest.mark.parametrize(
    "state, expected",
    [
        (CircleState(), CircleRenderer),
        (PlainSubclass(), CircleRenderer),
        (BarState(), BarRenderer),
        (BarSubclass(), BarRenderer),
        (OverridingState(), BarRenderer),
        (ContourState(), VertexRenderer),
        (UnknownState(), None),
    ],
    ids=lambda v: getattr(v, "__name__", type(v).__name__),
)
def test_renderer_class(state, expected):
    # Twice: a lazy renderer is resolved by the first lookup
    assert get_renderer_class_for_state(state) is expected
    assert get_renderer_class_for_state(state) is expected


def test_a_subclass_draws_as_its_parent():
    look = dict(radius=30, fill_color=Color("#ff0000"))
    assert _svg(PlainSubclass(**look)) == _svg(CircleState(**look))


def test_a_state_with_only_contours_draws_them():
    assert "<path" in _svg(ContourState(fill_color=Color("#ff0000")))


def test_a_state_without_any_renderer_is_an_error():
    with pytest.raises(RuntimeError, match="UnknownState"):
        get_renderer_instance_for_state(UnknownState())


def test_registered_means_that_the_lookup_finds_one():
    assert is_renderer_registered_for_state(CircleState)
    assert is_renderer_registered_for_state(PlainSubclass)
    assert not is_renderer_registered_for_state(UnknownState)
