"""Two keystates of an element can't share a time; one with two states can."""

import pytest

from svan2d.primitive.state.circle import CircleState
from svan2d.velement import VElement, VElementGroup
from svan2d.velement.keystate import KeyState
from svan2d.velement.velement_group import VElementGroupState

A, B, C = (CircleState(radius=r) for r in (10, 20, 30))


@pytest.mark.parametrize(
    "element",
    [
        VElement().keystate(A, at=0.0).keystate(B, at=0.5).keystate(C, at=0.5),
        # Not next to each other, and not in order
        VElement().keystate(B, at=0.5).keystate(A, at=0.0).keystate(C, at=0.5),
        VElement().keystates([A, B, C], at=[0.0, 0.5, 0.5]),
        VElement().keystate(A, at=0.5).segment([KeyState(state=B, time=0.5)]),
        # Spread out between two anchors at 0.5
        VElement().keystate(A, at=0.5).keystate(B).keystate(C, at=0.5),
        VElementGroup()
        .keystate(VElementGroupState(), at=0.5)
        .keystate(VElementGroupState(scale=2), at=0.5),
    ],
    ids=["mid-run", "out of order", "keystates", "segment", "implicit", "group"],
)
def test_same_time_is_an_error(element):
    # Asked again, it says the same
    for _ in range(2):
        with pytest.raises(ValueError, match=r"at=0\.5.*\[incoming, outgoing\]"):
            element.get_frame(0.5)


def test_one_keystate_with_two_states_switches():
    element = VElement().keystate(A, at=0.0).keystate([B, C], at=0.5).keystate(A, at=1.0)
    assert element.get_frame(0.5) == B
    assert element.get_frame(0.5001).radius > 29
