"""A frame_fn on an element with keystates gets the state they give at the time:
the keystates say what is chosen, the function adds what has to be computed."""

from dataclasses import replace

import pytest

from svan2d.core.point2d import Point2D
from svan2d.primitive.state.circle import CircleState
from svan2d.transition import easing
from svan2d.velement import VElement, VElementGroup
from svan2d.velement.velement_group import VElementGroupState
from svan2d.vscene import RenderSession, VScene

HIDDEN = CircleState(radius=10, opacity=0.0)
SHOWN = replace(HIDDEN, opacity=1.0)


def _moving(state, t):
    return replace(state, pos=Point2D(100 * t, 0))


def _fading():
    return VElement().keystate(HIDDEN, at=0.2).keystate(SHOWN, at=0.6)


@pytest.mark.unit
class TestStateGiven:
    def test_it_is_the_one_between_the_keystates(self):
        frame = _fading().frame_fn(_moving).get_frame(0.4)
        assert frame.opacity == pytest.approx(0.5)
        assert frame.pos == Point2D(40, 0)

    def test_it_follows_the_transition(self):
        element = (
            VElement()
            .keystate(HIDDEN, at=0.0)
            .transition(easing=easing.in_quad)
            .keystate(SHOWN, at=1.0)
        )
        for t in (0.0, 0.3, 0.8, 1.0):
            moving = element.frame_fn(_moving).get_frame(t)
            assert moving.opacity == element.get_frame(t).opacity
            assert moving.pos == Point2D(100 * t, 0)

    def test_it_has_the_fields_with_keystates_of_their_own(self):
        element = _fading().attributes(keystates_dict={"radius": [10, 30]})
        assert element.frame_fn(_moving).get_frame(0.5).radius == pytest.approx(20)

    def test_a_single_state_lasts_throughout(self):
        element = VElement(state=SHOWN).frame_fn(_moving)
        for t in (0.0, 0.5, 1.0):
            assert element.get_frame(t) == replace(SHOWN, pos=Point2D(100 * t, 0))

    def test_a_dual_state_switches_beneath_it(self):
        element = (
            VElement()
            .keystate(HIDDEN, at=0.0)
            .keystate([HIDDEN, SHOWN], at=0.5)
            .keystate(SHOWN, at=1.0)
            .frame_fn(_moving)
        )
        assert [element.get_frame(t).opacity for t in (0.4, 0.5, 0.6)] == [0, 0, 1]

    def test_both_see_the_eased_time(self):
        element = _fading().frame_fn(_moving).element_easing(lambda t: t / 2)
        frame = element.get_frame(0.8)
        assert frame.opacity == pytest.approx(0.5)
        assert frame.pos == Point2D(40, 0)

    def test_the_order_of_the_calls_makes_no_difference(self):
        before = VElement().frame_fn(_moving).keystate(HIDDEN, at=0.2)
        before = before.keystate(SHOWN, at=0.6)
        after = _fading().frame_fn(_moving)
        times = [i / 10 for i in range(11)]
        assert [before.get_frame(t) for t in times] == [
            after.get_frame(t) for t in times
        ]


@pytest.mark.unit
class TestExistence:
    def test_it_is_not_asked_outside_the_keystates(self):
        asked = []

        def noting(state, t):
            asked.append(t)
            return state

        element = _fading().frame_fn(noting)
        frames = {t: element.get_frame(t) for t in (0.1, 0.2, 0.6, 0.7)}
        assert [t for t, frame in frames.items() if frame is not None] == [0.2, 0.6]
        assert asked == [0.2, 0.6]

    def test_the_scene_knows_its_time_range(self):
        scene = VScene().add_element(_fading().frame_fn(_moving))
        assert scene.get_animation_time_range() == (0.2, 0.6)

    def test_it_is_animatable_with_one_keystate(self):
        assert VElement(state=SHOWN).frame_fn(_moving).is_animatable()


@pytest.mark.unit
def test_a_base_state_as_well_is_an_error():
    element = _fading().frame_fn(_moving, base_state=SHOWN)
    with pytest.raises(ValueError, match="base_state"):
        element.get_frame(0.4)


@pytest.mark.unit
class TestSettling:
    """The keystates come to rest at 0.3, the function never does."""

    def _element(self):
        return (
            VElement()
            .keystate(HIDDEN, at=0.0)
            .keystate(SHOWN, at=0.3)
            .keystate(SHOWN, at=1.0)
            .frame_fn(_moving)
        )

    def test_it_goes_on_moving_in_a_session(self):
        scene = VScene(width=300, height=100).add_element(self._element())
        session = RenderSession()
        for t in (0.5, 0.7, 1.0):
            kept = scene.to_svg(frame_time=t, log=False, session=session)
            assert kept == scene.to_svg(frame_time=t, log=False)

    def test_the_function_may_say_that_it_has_settled(self):
        def settling(state, t):
            return replace(state, is_final=t >= 0.8)

        element = self._element().frame_fn(settling)
        assert [element.get_frame(t).is_final for t in (0.5, 0.9)] == [False, True]


@pytest.mark.unit
class TestGroup:
    def test_a_group_as_well(self):
        still = VElementGroupState()
        group = (
            VElementGroup(elements=[VElement(state=SHOWN)])
            .keystates([replace(still, opacity=0.0), still])
            .frame_fn(lambda state, t: replace(state, rotation=90 * t))
        )
        frame = group.get_frame(0.5)
        assert (frame.opacity, frame.rotation) == (pytest.approx(0.5), 45)

    def test_a_group_easing_leaves_the_base_state(self):
        """The group stands still for its easing only without a frame_fn."""
        given = VElementGroupState(rotation=30)
        group = VElementGroup(
            elements=[VElement(state=SHOWN)], group_easing=easing.in_quad
        ).frame_fn(lambda state, t: state, base_state=given)
        assert group.get_frame(0.5) == given
