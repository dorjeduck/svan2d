"""Builder calls keep what earlier calls set."""

from dataclasses import fields

from svan2d.primitive.state.circle import CircleState
from svan2d.transition import easing
from svan2d.velement import VElement
from svan2d.velement.keystate import KeyState
from svan2d.velement.transition import TransitionConfig, merge_transitions

A = CircleState(radius=10)
B = CircleState(radius=20)


def _frame(state, t):
    return CircleState(radius=100 * t)


def _pinned(start, end, t):
    return CircleState(radius=77)


def _straight(p1, p2, t):
    return p1.lerp(p2, t)


def test_frame_fn_survives_later_builder_calls():
    element = VElement().frame_fn(_frame, base_state=A)
    for later in (
        element.attributes(interpolation_dict={"pos": _straight}),
        element.default_transition(easing=easing.in_out),
        element.segment([KeyState(state=A, time=0.0), KeyState(state=B, time=1.0)]),
    ):
        assert later.get_frame(0.5) == CircleState(radius=50)


def test_covers_boundaries_survives_an_element_level_path():
    element = (
        VElement()
        .attributes(interpolation_dict={"pos": _straight})
        .keystate(A, at=0.0)
        .transition(state_interpolation=_pinned, covers_boundaries=True)
        .keystate(B, at=1.0)
    )
    assert element.get_frame(0.0) == CircleState(radius=77)


def test_default_transition_takes_what_transition_takes():
    turned = CircleState(radius=10, rotation=720)
    element = (
        VElement()
        .default_transition(exact_rotation=True)
        .keystate(A, at=0.0)
        .keystate(turned, at=1.0)
    )
    assert element.get_frame(0.5) == CircleState(radius=10, rotation=360)

    covered = (
        VElement()
        .default_transition(state_interpolation=_pinned, covers_boundaries=True)
        .keystate(A, at=0.0)
        .keystate(B, at=1.0)
    )
    assert covered.get_frame(0.0) == CircleState(radius=77)


def test_merge_keeps_every_field():
    full = TransitionConfig(
        easing=easing.in_out,
        easing_dict={"pos": easing.linear},
        morphing_config={"mapper": None},
        interpolation_dict={"pos": _straight},
        exact_rotation=True,
        state_interpolation=_pinned,
        covers_boundaries=True,
    )
    unset = TransitionConfig()
    # Every field of the config is set, so a new one can't be forgotten here
    for f in fields(TransitionConfig):
        assert getattr(full, f.name) != getattr(unset, f.name), f.name
    assert merge_transitions(full, unset) == full
    assert merge_transitions(unset, full) == full


def test_merge_is_per_field_and_the_new_one_wins():
    base = TransitionConfig(easing_dict={"pos": easing.linear, "radius": easing.linear})
    new = TransitionConfig(easing_dict={"radius": easing.in_out})
    assert merge_transitions(base, new).easing_dict == {
        "pos": easing.linear,
        "radius": easing.in_out,
    }
