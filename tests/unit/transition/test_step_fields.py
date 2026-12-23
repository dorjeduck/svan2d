"""Fields a state declares as not interpolatable switch half way."""

from dataclasses import fields, replace

from svan2d.primitive.state.base import State
from svan2d.primitive.state.circle import CircleState
from svan2d.primitive.state.path_band import PathBandState
from svan2d.primitive.state.perforated import PerforatedCircleState
from svan2d.primitive.state.perforated import Circle as Hole
from svan2d.transition import easing
from svan2d.velement import VElement


def _late(t):
    return 0.0 if t < 0.9 else 1.0


def _at(start, end, t):
    return (
        VElement().keystate(start, at=0.0).transition(easing=_late).keystate(end, at=1.0)
    ).get_frame(t)


def test_a_kind_of_state_declares_its_own():
    assert "segments" in PathBandState().NON_INTERPOLATABLE_FIELDS
    assert "holes" in PerforatedCircleState(radius=10).NON_INTERPOLATABLE_FIELDS
    for state in (PathBandState(), PerforatedCircleState(radius=10), CircleState()):
        assert "y_up" in state.NON_INTERPOLATABLE_FIELDS


def test_it_is_no_field_of_the_state():
    assert "NON_INTERPOLATABLE_FIELDS" not in {f.name for f in fields(State)}


def test_they_switch_half_way_whatever_the_easing():
    start = PathBandState(stroke_widths=())
    end = replace(start, stroke_widths=None)
    assert _at(start, end, 0.4).stroke_widths == ()
    assert _at(start, end, 0.6).stroke_widths is None

    one = PerforatedCircleState(radius=50, holes=[Hole(radius=5)])
    two = replace(one, holes=[Hole(radius=5), Hole(radius=9)])
    assert len(_at(one, two, 0.4).holes) == 1
    assert len(_at(one, two, 0.6).holes) == 2
