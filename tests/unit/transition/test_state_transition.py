"""A transition is prepared once, for shapes in lists, clips and masks as for
shapes that stand alone."""

import math
from dataclasses import replace

import pytest

from svan2d.core import Color, Point2D
from svan2d.primitive.state import (
    CircleState,
    LineState,
    PerforatedCircleState,
    PerforatedStarState,
    SquareState,
    StarState,
    StateCollectionState,
    TriangleState,
)
from svan2d.primitive.state.perforated import Circle
from svan2d.transition.mapping import GreedyMapper
from svan2d.transition.vertex_alignment import AngularAligner
from svan2d.velement import MorphingConfig, VElement

TIMES = (0.1, 0.3, 0.5, 0.7, 0.9)
CIRCLE, SQUARE = CircleState(radius=20), SquareState(size=30)


class CountingAligner(AngularAligner):
    calls = 0

    def align(self, *args, **kwargs):
        self.calls += 1
        return super().align(*args, **kwargs)


class CountingMapper(GreedyMapper):
    lists = 0

    def map(self, start_items, end_items, get_position):
        self.lists += any(isinstance(item, CircleState) for item in start_items)
        return super().map(start_items, end_items, get_position)


def element(start, end, config=None):
    return (
        VElement()
        .keystate(start, at=0.0)
        .transition(morphing_config=config)
        .keystate(end, at=1.0)
    )


def outlines(collection):
    return [
        [(point.x, point.y) for point in member.get_contours().outer.vertices]
        for member in collection.states
    ]


@pytest.mark.parametrize(
    "start, end",
    [
        (CIRCLE, SQUARE),
        (CIRCLE, replace(SQUARE, rotation=60)),
        (StateCollectionState(states=[CIRCLE]), StateCollectionState(states=[SQUARE])),
        (replace(CIRCLE, clip_state=CIRCLE), replace(CIRCLE, clip_state=SQUARE)),
        (replace(CIRCLE, mask_state=CIRCLE), replace(CIRCLE, mask_state=SQUARE)),
        (replace(CIRCLE, clip_states=[CIRCLE]), replace(CIRCLE, clip_states=[SQUARE])),
        (
            StateCollectionState(states=[StateCollectionState(states=[CIRCLE])]),
            StateCollectionState(states=[StateCollectionState(states=[SQUARE])]),
        ),
    ],
    ids=["alone", "turning", "list", "clip", "mask", "clips", "list in a list"],
)
def test_outlines_are_lined_up_once(start, end):
    aligner = CountingAligner()
    animated = element(start, end, MorphingConfig(vertex_aligner=aligner))
    for t in TIMES:
        animated.get_frame(t)
    assert aligner.calls == 1


def test_list_members_are_matched_once():
    mapper = CountingMapper()
    animated = element(
        StateCollectionState(states=[CIRCLE, replace(CIRCLE, pos=Point2D(50, 0))]),
        StateCollectionState(states=[CIRCLE]),
        MorphingConfig(mapper=mapper),
    )
    for t in TIMES:
        animated.get_frame(t)
    assert mapper.lists == 1


@pytest.mark.parametrize(
    "field, base, start, end",
    [
        ("clip_state", CIRCLE, CIRCLE, SQUARE),
        ("states", StateCollectionState(states=[]), [CIRCLE], [SQUARE]),
    ],
)
def test_a_field_with_its_own_timeline_prepares_it_too(
    monkeypatch, field, base, start, end
):
    calls = []
    align = AngularAligner.align

    def counting(self, *args, **kwargs):
        calls.append(1)
        return align(self, *args, **kwargs)

    monkeypatch.setattr(AngularAligner, "align", counting)
    animated = (
        VElement()
        .attributes(keystates_dict={field: [start, end]})
        .keystates([base, replace(base, rotation=40)])
    )
    for t in TIMES:
        animated.get_frame(t)
    assert len(calls) == 1


def test_frames_do_not_depend_on_their_order():
    start = StateCollectionState(states=[CIRCLE, replace(SQUARE, pos=Point2D(60, 0))])
    end = StateCollectionState(states=[StarState(), replace(CIRCLE, radius=40)])
    forwards, backwards = element(start, end), element(start, end)
    there = [outlines(forwards.get_frame(t)) for t in TIMES]
    back = [outlines(backwards.get_frame(t)) for t in reversed(TIMES)]
    assert there == back[::-1]


@pytest.mark.parametrize("t", TIMES)
def test_a_list_member_can_lose_its_holes(t):
    """The end has no field for them."""
    perforated = PerforatedCircleState(
        radius=40, holes=[Circle(radius=5, pos=Point2D(10, 0))]
    )
    animated = element(
        StateCollectionState(states=[perforated]),
        StateCollectionState(states=[TriangleState(size=30)]),
    )
    (member,) = animated.get_frame(t).states
    assert len(member._aligned_contours.holes) == 1


def test_a_function_for_an_unknown_field_is_an_error():
    animated = (
        VElement()
        .keystate(CIRCLE, at=0.0)
        .transition(interpolation_dict={"radios": lambda a, b, t: a})
        .keystate(replace(CIRCLE, fill_color=Color("#FF0000")), at=1.0)
    )
    with pytest.raises(AttributeError, match="radios"):
        animated.get_frame(0.5)


@pytest.mark.parametrize("eased_t, shown", [(-0.2, CIRCLE), (1.2, SQUARE)])
def test_an_easing_beyond_the_ends_leaves_list_members_at_them(eased_t, shown):
    animated = (
        VElement()
        .keystate(StateCollectionState(states=[CIRCLE]), at=0.0)
        .transition(easing=lambda t: eased_t)
        .keystate(StateCollectionState(states=[SQUARE]), at=1.0)
    )
    assert animated.get_frame(0.5).states == [shown]


def test_one_easing_for_the_whole_segment():
    animated = (
        VElement()
        .keystate(CIRCLE, at=0.0)
        .transition(easing=lambda t: t**2)
        .keystate(replace(CIRCLE, radius=40, opacity=0), at=1.0)
    )
    state = animated.get_frame(0.5)
    assert (state.radius, state.opacity) == (25, 0.75)


def test_a_state_on_its_way_is_not_final():
    """Even if the ends say so, as states taken from another element may."""
    start, end = replace(CIRCLE, is_final=True), replace(SQUARE, is_final=True)
    animated = element(start, end)
    assert not any(animated.get_frame(t).is_final for t in TIMES)


# Shapes in lists, clips and masks behave like shapes that stand alone

LINE = LineState(length=80, stroke_color=Color("#0000FF"), stroke_width=2)
RED = CircleState(radius=40, fill_color=Color("#FF0000"))


def in_a_list(start, end):
    animated = element(
        StateCollectionState(states=[start]), StateCollectionState(states=[end])
    )
    return lambda t: animated.get_frame(t).states[0]


def in_a_mask(start, end):
    animated = element(replace(RED, mask_state=start), replace(RED, mask_state=end))
    return lambda t: animated.get_frame(t).mask_state


@pytest.mark.parametrize("place", [in_a_list, in_a_mask])
@pytest.mark.parametrize("start, end", [(LINE, RED), (RED, LINE)])
@pytest.mark.parametrize("t", TIMES)
def test_the_fill_fades_when_an_outline_opens_or_closes(place, start, end, t):
    member, alone = place(start, end)(t), element(start, end).get_frame(t)
    assert member.fill_opacity == alone.fill_opacity
    assert member.fill_color == alone.fill_color


@pytest.mark.parametrize("start, end", [(LINE, RED), (RED, LINE)])
def test_an_open_shape_has_the_color_of_the_closed_one_and_no_fill(start, end):
    animated = element(start, end)
    shares = {t: t if end is RED else 1 - t for t in TIMES}
    for t, share in shares.items():
        state = animated.get_frame(t)
        assert state.fill_color == RED.fill_color
        assert state.fill_opacity == pytest.approx(share)


@pytest.mark.parametrize("field", ["clip_state", "mask_state"])
@pytest.mark.parametrize("t", TIMES)
def test_a_list_member_keeps_its_clip(field, t):
    start = replace(RED, **{field: SquareState(size=20)})
    end = replace(RED, radius=60, **{field: SquareState(size=40)})
    member, alone = in_a_list(start, end)(t), element(start, end).get_frame(t)
    assert getattr(member, field) == getattr(alone, field)
    assert getattr(member, field).size == pytest.approx(20 + 20 * t)


def test_a_list_member_matches_its_holes_like_a_shape_alone():
    def with_holes(*places):
        return PerforatedCircleState(
            radius=60, holes=[Circle(radius=5, pos=place) for place in places]
        )

    start = with_holes(Point2D(-40, 0), Point2D(-30, 0), Point2D(40, 0))
    end = PerforatedStarState(
        outer_radius=90,
        inner_radius=70,
        holes=[Circle(radius=5, pos=place) for place in (Point2D(35, 5), Point2D(-35, 5))],
    )

    def holes(state):
        return [
            [(point.x, point.y) for point in hole.vertices]
            for hole in state.get_contours().holes
        ]

    member, alone = in_a_list(start, end)(0.3), element(start, end).get_frame(0.3)
    assert holes(member) == holes(alone)


# The rotation of a shape is applied to the outline in between, so it has no
# say in which points belong together


def alone(start, end):
    return element(start, end).get_frame


@pytest.mark.parametrize("place", [alone, in_a_list, in_a_mask])
@pytest.mark.parametrize("rotation", [30, 90, 180, 270, 720])
@pytest.mark.parametrize("t", TIMES)
def test_a_shape_that_turns_morphs_like_one_that_does_not(place, rotation, t):
    star = StarState(outer_radius=50, inner_radius=20)
    turning = place(star, replace(RED, rotation=rotation))(t)
    still = place(star, RED)(t)
    assert (
        turning.get_contours().outer.vertices == still.get_contours().outer.vertices
    )


def test_a_shape_does_not_shrink_as_it_turns():
    def reach(state):
        return min(
            math.hypot(point.x, point.y) for point in state.get_contours().outer.vertices
        )

    square = SquareState(size=60)
    halfway = element(square, replace(RED, radius=30, rotation=180)).get_frame(0.5)
    assert reach(halfway) == pytest.approx(30, abs=0.5)
