"""A frame depends on the scene and the time only, never on the frames rendered
before it, not even in the same session, and carries every def it refers to."""

import random
import re
from dataclasses import replace

import pytest

from svan2d.core.color import Color
from svan2d.core.point2d import Point2D
from svan2d.primitive.effect.gradient.linear import LinearGradient
from svan2d.primitive.effect.gradient.gradient_stop import GradientStop
from svan2d.primitive.state.circle import CircleState
from svan2d.primitive.state.line import LineState
from svan2d.primitive.state.ring import RingState
from svan2d.primitive.state.square import SquareState
from svan2d.primitive.state.star import StarState
from svan2d.primitive.state.state_collection import StateCollectionState
from svan2d.transition.scene import Fade
from svan2d.velement import VElement, VElementGroup
from svan2d.velement.velement_group import VElementGroupState
from svan2d.vscene import RenderSession, VScene, VSceneComposite, VSceneSequence

TIMES = [i / 20 for i in range(21)]

START = CircleState(pos=Point2D(-40, 0), radius=10, fill_color=Color("red"))
END = replace(START, pos=Point2D(40, 0), fill_color=Color("green"))
SQUARE = SquareState(size=50, fill_color=Color("blue"), stroke_width=2)
STAR = StarState(pos=Point2D(20, 10), fill_color=Color("yellow"))
LINE = LineState(length=80, stroke_color=Color("red"), stroke_width=3)


def _held(start=START, end=END, arrive=0.4, until=1.0):
    """Moves from start to end by `arrive`, then holds there until `until`."""
    return (
        VElement()
        .keystate(start, at=0.0)
        .keystate(end, at=arrive)
        .keystate(end, at=until)
    )


def _scene(*elements, **kwargs):
    return VScene(width=200, height=200, **kwargs).add_elements(list(elements))


def _there_and_back(t):
    return 1 - abs(2 * t - 1)


def _settling_frame_fn(state, t):
    settled = t >= 0.5
    return replace(state, pos=Point2D(80 * min(t, 0.5), 0), is_final=settled)


SCENES = {
    "held": lambda: _scene(_held()),
    "held_until_before_the_end": lambda: _scene(_held(until=0.7)),
    "reverse": lambda: _scene(_held(), reverse=True),
    "timeline_there_and_back": lambda: _scene(
        _held(), timeline_easing=_there_and_back
    ),
    "timeline_past_the_end": lambda: _scene(
        _held(), timeline_easing=lambda t: 1.2 * t
    ),
    "element_there_and_back": lambda: _scene(_held().element_easing(_there_and_back)),
    # Red at the first and the last frame, green in between
    "dual_state_ends": lambda: _scene(
        VElement()
        .keystate([START, END], at=0.0)
        .keystate([END, START], at=1.0, render_index=1)
    ),
    "hidden_last_keystate": lambda: _scene(
        VElement().keystate(END, at=0.0).keystate(END, at=1.0, render_index=None)
    ),
    "frame_fn_settles": lambda: _scene(
        VElement().frame_fn(_settling_frame_fn, base_state=START)
    ),
    # Morphs: chained, turning, and through a keystate with two states
    "morph_chain": lambda: _scene(
        VElement().keystates([START, SQUARE, STAR, replace(END, rotation=0)])
    ),
    "turning_morph": lambda: _scene(
        VElement().keystates([SQUARE, replace(STAR, rotation=70)])
    ),
    "dual_state_morph": lambda: _scene(
        VElement()
        .keystate(START, at=0.0)
        .keystate([SQUARE, STAR], at=0.5, render_index=1)
        .keystate(END, at=1.0)
    ),
    "line_to_shape_and_back": lambda: _scene(
        VElement().keystates([LINE, SQUARE, LINE])
    ),
    "group": lambda: _scene(
        VElementGroup(elements=[_held(), _held(arrive=0.6)])
        .keystate(VElementGroupState(), at=0.0)
        .keystate(VElementGroupState(rotation=45), at=0.3)
        .keystate(VElementGroupState(rotation=45), at=1.0)
    ),
    "group_there_and_back": lambda: _scene(
        VElementGroup(elements=[_held()], group_easing=_there_and_back)
    ),
    "group_with_moving_clip": lambda: _scene(
        VElementGroup(elements=[_held(arrive=0.2)])
        .keystate(VElementGroupState(), at=0.0)
        .keystate(VElementGroupState(), at=1.0)
        .clip(VElement().keystate(START, at=0.0).keystate(END, at=1.0))
    ),
    # Scenes in scenes, with the same elements at different times of their own
    "sequence": lambda: (
        lambda scene: VSceneSequence()
        .scene(scene, duration=1)
        .transition(Fade(duration=0.4, overlapping=True))
        .scene(scene, duration=1)
    )(_scene(_held())),
    "composite": lambda: (
        lambda element: VSceneComposite(
            [_scene(element), _scene(element, reverse=True)]
        )
    )(_held()),
    "pause_overlay": lambda: (
        lambda element: _scene(element).add_pause(
            at=0.5, fraction=0.5, overlay=element
        )
    )(_held()),
}

_SHUFFLED = random.Random(1).sample(TIMES, len(TIMES))
ORDERS = {
    "forward": TIMES,
    "backward": TIMES[::-1],
    "shuffled": _SHUFFLED,
    "twice": TIMES + TIMES,
}


def _svg(scene, t, session=None):
    """The frame's SVG, its random def ids replaced by their order of appearance
    and every element written out where it is shown."""
    names: dict[str, str] = {}
    svg = re.sub(
        r"\b(?:hole-mask|clip|mask|filter|gradient|pattern)-[0-9a-f]{7,8}\b",
        lambda m: names.setdefault(m.group(), f"id{len(names)}"),
        scene.to_svg(frame_time=t, log=False, session=session),
    )
    # drawsvg writes an object that is in the picture twice once, with an id, and
    # refers to it the second time
    twice = {id_: tag for tag, id_ in re.findall(r'(<[^<>]*) id="(d\d+)" />', svg)}
    for id_, tag in twice.items():
        svg = svg.replace(f'<use xlink:href="#{id_}" />', f"{tag} />")
    return re.sub(r' id="d\d+"', "", svg)


@pytest.mark.parametrize("order", ORDERS)
@pytest.mark.parametrize("name", SCENES)
def test_frame_does_not_depend_on_earlier_frames(name, order):
    build = SCENES[name]
    scene, session = build(), RenderSession()
    for t in ORDERS[order]:
        # A scene that has rendered nothing yet shows what the frame should be
        expected = _svg(build(), t)
        assert _svg(scene, t, session) == expected, f"t={t}"
        assert _svg(scene, t) == expected, f"t={t}, without a session"


def test_group_children_follow_the_asked_time_after_it_settled():
    scene, session = SCENES["group"](), RenderSession()
    group = scene.elements[0]
    assert isinstance(group, VElementGroup)
    for t in (0.8, 0.1, 0.9):
        scene.to_drawing(frame_time=t, session=session)
    assert group.get_frame(0.1) == SCENES["group"]().elements[0].get_frame(0.1)


def test_a_group_draws_its_children_at_the_time_of_its_state():
    """Whatever it was asked for in between."""
    group = SCENES["group_there_and_back"]().elements[0]
    assert isinstance(group, VElementGroup)
    state = group.get_frame(0.1)
    group.get_frame(0.4)
    drawn = group.render_state(state, t=0.1)
    assert drawn == group.render_at_frame_time(0.1)
    assert drawn != group.render_at_frame_time(0.4)


CLIPPED = replace(START, clip_state=CircleState(radius=5, fill_color=Color("black")))
RING = RingState(outer_radius=40, inner_radius=20, fill_color=Color("blue"))
GRADIENT = LinearGradient(
    Point2D(0, 0),
    Point2D(10, 0),
    (GradientStop(0, Color("red")), GradientStop(1, Color("blue"))),
)

DEF_ELEMENTS = {
    "clipped_child_of_a_collection": lambda: _held(
        StateCollectionState(states=[CLIPPED]),
        StateCollectionState(states=[CLIPPED], pos=Point2D(10, 0)),
    ),
    "morph_into_a_ring": lambda: _held(START, RING),
    "gradient": lambda: _held(
        replace(START, fill_gradient=GRADIENT), replace(END, fill_gradient=GRADIENT)
    ),
    "clipped_group": lambda: SCENES["group_with_moving_clip"]().elements[0],
}


@pytest.mark.parametrize("name", DEF_ELEMENTS)
def test_every_frame_has_the_defs_it_refers_to(name):
    scene = _scene(DEF_ELEMENTS[name]())
    session = RenderSession()
    for t in TIMES:
        svg = scene.to_svg(frame_time=t, log=False, session=session)
        used = set(re.findall(r"url\(#([^)]+)\)", svg))
        defined = set(re.findall(r'\bid="([^"]+)"', svg))
        assert used <= defined, f"t={t}"
