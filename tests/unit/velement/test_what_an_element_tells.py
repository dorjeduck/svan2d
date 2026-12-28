"""What an element tells about itself without giving away its builder."""

import pytest

from svan2d.primitive.state.circle import CircleState
from svan2d.transition import easing
from svan2d.velement import VElement, VElementGroup, VElementGroupState

A = CircleState(radius=10)
B = CircleState(radius=20)
C = CircleState(radius=30)


@pytest.mark.unit
class TestLastKeystate:
    def test_it_has_state_and_time(self):
        last = VElement().keystate(A, at=0.1).keystate(B, at=0.6).last_keystate
        assert (last.state, last.time) == (B, 0.6)

    def test_a_dual_state_has_both(self):
        last = VElement().keystate(A, at=0.1).keystate([B, C], at=0.6).last_keystate
        assert (last.state, last.outgoing_state) == (B, C)

    def test_the_time_is_none_where_it_was_left_open(self):
        assert VElement(state=A).last_keystate.time is None

    def test_there_is_none_without_keystates(self):
        assert VElement().last_keystate is None
        assert VElement().frame_fn(lambda state, t: A).last_keystate is None

    def test_it_can_be_asked_while_a_transition_waits_for_the_next(self):
        element = VElement().keystate(A, at=0.4).transition(easing=easing.in_out)
        assert element.last_keystate.time == 0.4

    def test_a_group_as_well(self):
        state = VElementGroupState(rotation=30)
        assert VElementGroup().keystate(state, at=0.3).last_keystate.state == state


@pytest.mark.unit
class TestOwnClock:
    def test_an_element_easing_is_one(self):
        element = VElement(state=A)
        assert not element.has_own_clock
        eased = element.element_easing(easing.in_out)
        assert eased.has_own_clock
        assert not eased.element_easing(None).has_own_clock

    def test_a_group_easing_is_one(self):
        assert not VElementGroup().has_own_clock
        assert VElementGroup(group_easing=easing.in_out).has_own_clock
