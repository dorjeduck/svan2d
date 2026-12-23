"""Which states and which morphing config a morph is aligned with."""

import pytest

from svan2d.core.color import Color
from svan2d.primitive.state.base_vertex import VertexState
from svan2d.primitive.state.circle import CircleState
from svan2d.primitive.state.square import SquareState
from svan2d.primitive.state.star import StarState
from svan2d.transition import easing
from svan2d.transition.vertex_alignment import AngularAligner
from svan2d.velement import VElement
from svan2d.velement.morphing import MorphingConfig


class RecordingAligner(AngularAligner):
    def __init__(self):
        super().__init__()
        self.calls = 0

    def align(self, *args, **kwargs):
        self.calls += 1
        return super().align(*args, **kwargs)


@pytest.mark.parametrize("rotation", [0, 60])
def test_a_morph_uses_the_config_of_the_keystate_it_starts_from(rotation):
    first, second = RecordingAligner(), RecordingAligner()
    element = (
        VElement()
        .keystate(CircleState(radius=20), at=0.0)
        .transition(morphing_config=MorphingConfig(vertex_aligner=first))
        .keystate(SquareState(size=30, rotation=rotation), at=0.5)
        .transition(morphing_config=MorphingConfig(vertex_aligner=second))
        .keystate(StarState(), at=1.0)
    )
    element.get_frame(0.25)
    assert (first.calls, second.calls) == (1, 0)
    element.get_frame(0.75)
    assert (first.calls, second.calls) == (1, 1)


def test_a_later_transition_without_config_does_not_hide_it():
    aligner = RecordingAligner()
    element = (
        VElement()
        .keystate(CircleState(radius=20), at=0.0)
        .transition(morphing_config=MorphingConfig(vertex_aligner=aligner))
        .keystate(SquareState(size=30), at=0.5)
        .transition(easing=easing.in_out)
        .keystate(SquareState(size=40), at=1.0)
    )
    element.get_frame(0.25)
    assert aligner.calls == 1


def test_a_still_morph_is_aligned_once():
    aligner = RecordingAligner()
    element = (
        VElement()
        .keystate(CircleState(radius=20), at=0.0)
        .transition(morphing_config=MorphingConfig(vertex_aligner=aligner))
        .keystate(SquareState(size=30), at=1.0)
    )
    for t in (0.2, 0.4, 0.6):
        element.get_frame(t)
    assert aligner.calls == 1


def test_a_morph_leaves_a_dual_state_keystate_alone():
    circle = CircleState(radius=20, fill_color=Color("red"))
    square = SquareState(size=30, fill_color=Color("green"))
    star = StarState(fill_color=Color("blue"))
    element = (
        VElement()
        .keystate(circle, at=0.0)
        .keystate([square, star], at=0.5, render_index=1)
        .keystate(circle, at=1.0)
    )
    element.get_frame(0.25)
    element.get_frame(0.75)
    assert element.get_frame(0.5) == star
    # The second half starts from the star, not from the square
    start = element.get_frame(0.51)
    assert isinstance(start, VertexState)
    assert start.fill_color is not None and start.fill_color.b > 200
