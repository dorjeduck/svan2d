"""What there is of an element to bump into.

It is worked out from what the element shows, and knows nothing of the engine that
lets it collide. Outlines are in the element's own coordinates, with y up: around its
pos, and before its rotation.
"""

from __future__ import annotations

import math
from dataclasses import dataclass, replace
from typing import Sequence, TypeAlias, cast

from svan2d.core.point2d import Point2D
from svan2d.core.transform import (
    Rotate,
    Scale,
    SkewX,
    SkewY,
    Transform,
    Translate,
    transformed_point,
)
from svan2d.font.metrics import text_box
from svan2d.primitive.state.base import State
from svan2d.primitive.state.base_color import ColorState
from svan2d.primitive.state.base_vertex import VertexState
from svan2d.primitive.state.circle import CircleState
from svan2d.primitive.state.number import NumberFormat, NumberState
from svan2d.primitive.state.text import TextState
from svan2d.velement.base_velement import BaseVElement
from svan2d.velement.velement_group import (
    VElementGroup,
    VElementGroupState,
    group_transform,
)

ORIGIN = Point2D(0, 0)


@dataclass(frozen=True)
class Look:
    """What an element shows at one time: its state, and the looks of its children."""

    state: State
    parts: tuple[Look, ...] = ()

    def in_place(self) -> Look:
        """The same, neither moved nor turned: equal as long as the outline is."""
        return replace(self, state=replace(self.state, pos=ORIGIN, rotation=0.0))


@dataclass(frozen=True)
class Disc:
    center: Point2D
    radius: float


@dataclass(frozen=True)
class Strip:
    """A line, and all that is within `margin` of it."""

    points: tuple[Point2D, ...]
    margin: float


@dataclass(frozen=True)
class Area:
    """What is inside the edge but in none of the holes, and `margin` around it."""

    edge: tuple[Point2D, ...]
    holes: tuple[tuple[Point2D, ...], ...]
    margin: float


Outline: TypeAlias = Disc | Strip | Area


def look_at(
    element: BaseVElement, t: float, stand_in: State | None = None
) -> Look | None:
    """What the element shows at the time `t`, None where it doesn't exist.

    A `stand_in` is what there is to bump into instead of the element's own shape. It
    goes where the element goes, and takes its scale and skew.
    """
    state = element.get_frame(t)
    if state is None:
        return None
    if stand_in is not None:
        return Look(state, (Look(stand_in),))
    if isinstance(element, VElementGroup):
        # The children run on the group's own time
        time = element._local_time(t)
        parts = (look_at(child, time) for child in element.elements)
        return Look(state, tuple(part for part in parts if part is not None))
    return Look(state)


def outlines_of(look: Look, outer: Transform = ()) -> list[Outline]:
    """All the outlines in the look, `outer` being what is done to it as a whole."""
    state = look.state
    if isinstance(state, VElementGroupState):
        transform = outer + group_transform(state)
    else:
        transform = outer + _state_transform(state)
    if look.parts or isinstance(state, VElementGroupState):
        return [o for part in look.parts for o in outlines_of(part, transform)]
    if state.y_up:
        transform += (Scale(1, -1),)
    if isinstance(state, VertexState):
        return [_outline(state, transform)]
    # Not those that lay the text along a path
    if type(state) in (TextState, NumberState):
        return _text_outlines(cast(TextState, state), transform)
    raise _needs_stand_in(f"{type(state).__name__} has no outline to bump into")


def _needs_stand_in(why: str) -> ValueError:
    return ValueError(
        f"{why}. Give the element a stand_in: a state with a shape about as large as "
        "what it draws."
    )


def _state_transform(state: State) -> Transform:
    """What a renderer does to the shape of a state."""
    return (
        Translate(state.pos.x, -state.pos.y),
        Rotate(-state.rotation),
        Scale(state.scale, state.scale),
        SkewX(-state.skew_x),
        SkewY(-state.skew_y),
    )


def _outline(state: VertexState, transform: Transform) -> Outline:
    margin = _stroke_margin(state, transform)
    if isinstance(state, CircleState) and state._aligned_contours is None:
        middle, right, down = _placed((ORIGIN, Point2D(1, 0), Point2D(0, 1)), transform)
        right, down = right - middle, down - middle
        lengths = math.hypot(*right), math.hypot(*down)
        slant = right.x * down.x + right.y * down.y
        if math.isclose(*lengths) and math.isclose(slant, 0, abs_tol=1e-9):
            return Disc(middle, state.radius * lengths[0] + margin)

    contours = state.get_contours()
    edge = _placed(contours.outer.vertices, transform)
    if not state.closed:
        return Strip(edge, margin)
    holes = tuple(_placed(hole.vertices, transform) for hole in contours.holes)
    return Area(edge, holes, margin)


def _text_outlines(state: TextState, transform: Transform) -> list[Outline]:
    """The box around a line of text."""
    if not isinstance(state.text, str):
        raise _needs_stand_in("A text of several lines has no box")
    if isinstance(state, NumberState) and state.format in (
        NumberFormat.AUTO_ALIGNED,
        NumberFormat.FIXED_ALIGNED,
    ):
        raise _needs_stand_in("A number aligned at its decimal point has no box")
    try:
        box = text_box(
            state.text,
            state.font_family,
            state.font_size,
            letter_spacing=state.letter_spacing_px,
            font_weight=state.font_weight,
            text_anchor=state.text_anchor,
            dominant_baseline=state.dominant_baseline,
        )
    except RuntimeError as error:
        raise _needs_stand_in(f"The text can't be measured: {error}") from error
    if box is None:
        return []
    left, top, right, bottom = box
    corners = [
        Point2D(left, top),
        Point2D(right, top),
        Point2D(right, bottom),
        Point2D(left, bottom),
    ]
    return [Area(_placed(corners, transform), (), _stroke_margin(state, transform))]


def _placed(points: Sequence[Point2D], transform: Transform) -> tuple[Point2D, ...]:
    """The points of a shape where the transform takes them, with y up."""
    moved = (transformed_point(transform, point.x, point.y) for point in points)
    return tuple(Point2D(x, -y) for x, y in moved)


def _stroke_margin(state: ColorState, transform: Transform) -> float:
    """How far the stroke goes beyond the shape: half of it, 0 where none is drawn."""
    color = state.stroke_color
    if color is None or color.is_none() or state.stroke_opacity == 0:
        return 0.0
    if state.non_scaling_stroke:
        return state.stroke_width / 2
    middle, right, down = _placed((ORIGIN, Point2D(1, 0), Point2D(0, 1)), transform)
    a, b = right - middle, down - middle
    return state.stroke_width / 2 * math.sqrt(abs(a.x * b.y - a.y * b.x))
