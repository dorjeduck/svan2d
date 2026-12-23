"""Asking an element for a frame never changes the element: its description
stays complete, and the timeline is compiled from it once, on the side."""

from dataclasses import replace

import pytest

from svan2d.core.point2d import Point2D
from svan2d.primitive.renderer.circle import CircleRenderer
from svan2d.primitive.state.circle import CircleState
from svan2d.primitive.state.square import SquareState
from svan2d.transition import easing
from svan2d.velement import KeyState, VElement, VElementGroup
from svan2d.velement.velement_group import VElementGroupState
from svan2d.vscene.vscene import VScene

TIMES = [i / 10 for i in range(11)]

A = CircleState(pos=Point2D(-40, 0), radius=10)
B = replace(A, pos=Point2D(40, 0), radius=30)
C = replace(A, radius=70)


def _frames(element):
    return [element.get_frame(t) for t in TIMES]


def _double(state, t):
    return replace(state, radius=10 + 2 * t)


# What can be done with an element, and an element each can be done to
CHANGES = {
    "keystate": lambda e: e.keystate(C, at=1.0),
    "keystates": lambda e: e.keystates([B, C], between=[0.6, 1.0]),
    "transition": lambda e: e.transition(easing=easing.in_quad).keystate(C, at=1.0),
    "default_transition": lambda e: e.default_transition(
        easing=easing.in_quad
    ).keystate(C, at=1.0),
    "attributes": lambda e: e.attributes(
        easing_dict={"radius": easing.in_quad},
        keystates_dict={"opacity": [0.2, 0.9]},
    ),
    "frame_fn": lambda e: e.frame_fn(_double, base_state=A),
    "segment": lambda e: e.segment([KeyState(state=C, time=1.0)]),
    "element_easing": lambda e: e.element_easing(easing.in_quad),
    "clip": lambda e: e.clip(VElement(state=SquareState(size=20))),
    "mask": lambda e: e.mask(VElement(state=SquareState(size=20))),
    "renderer": lambda e: e.renderer(CircleRenderer()),
}


def _element():
    return VElement().keystate(A, at=0.0).keystate(B, at=0.5)


@pytest.mark.unit
class TestDescriptionIsKept:
    @pytest.mark.parametrize("name", CHANGES)
    def test_an_element_can_be_changed_after_a_frame(self, name):
        change = CHANGES[name]
        used = _element()
        used.get_frame(0.3)
        assert _frames(change(used)) == _frames(change(_element()))

    @pytest.mark.parametrize("name", CHANGES)
    def test_changing_it_leaves_the_element_as_it_was(self, name):
        element = _element()
        before = _frames(element)
        CHANGES[name](element).get_frame(0.3)
        assert _frames(element) == before

    def test_a_group_can_be_changed_after_a_frame(self):
        def group():
            return VElementGroup(elements=[_element()]).keystate(
                VElementGroupState(), at=0.0
            )

        def change(g):
            return g.transition(easing=easing.in_quad).keystate(
                VElementGroupState(rotation=90), at=1.0
            )

        used = group()
        used.render_at_frame_time(0.0)
        assert _frames(change(used)) == _frames(change(group()))

    def test_a_single_state_is_not_doubled_in_the_description(self):
        """It is shown from 0 to 1, but remains one keystate to build on."""
        used = VElement(state=A)
        assert used.get_frame(1.0) is not None
        assert _frames(used.keystate(B)) == _frames(VElement().keystates([A, B]))

    def test_a_group_easing_alone_adds_nothing_to_the_description(self):
        """The group stands still from 0 to 1, but has no keystates of its own."""
        used = VElementGroup(elements=[_element()], group_easing=easing.in_quad)
        assert used.get_frame(1.0) is not None
        turned = used.keystates([VElementGroupState(), VElementGroupState(rotation=90)])
        assert turned.get_frame(1.0).rotation == 90

    def test_base_state_after_a_frame(self):
        element = _element()
        element.get_frame(0.3)
        assert element.base_state == A

    def test_an_unfinished_element_can_be_finished_after_the_error(self):
        unfinished = _element().transition(easing=easing.in_quad)
        with pytest.raises(ValueError, match="after the last keystate"):
            unfinished.get_frame(0.3)
        assert unfinished.keystate(C, at=1.0).get_frame(1.0) == C


@pytest.mark.unit
class TestTimeline:
    def test_compiled_once(self):
        element = _element()
        timeline = element._timeline
        element.get_frame(0.3)
        element.render()
        assert element._timeline is timeline

    def test_a_changed_element_has_its_own(self):
        element = _element()
        assert element.keystate(C, at=1.0)._timeline is not element._timeline

    def test_compiling_leaves_the_description_as_it_was(self):
        builder = VElement(state=A)._builder
        first, second = builder.compile(), builder.compile()
        assert first.keystates == second.keystates
        assert len(builder.keystates) == 1

    def test_a_frame_fn_has_no_keystates(self):
        timeline = VElement().frame_fn(_double, base_state=A)._timeline
        assert list(timeline.keystates) == []
        assert timeline.is_animatable
        assert timeline.state_at(0.5) == replace(A, radius=11)

    def test_time_range_does_not_wait_for_a_frame(self):
        scene = VScene().add_element(VElement().keystates([A, B], between=[0.2, 0.8]))
        assert scene.get_animation_time_range() == (0.2, 0.8)
