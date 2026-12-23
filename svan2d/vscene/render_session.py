"""What a run of frames keeps from one frame to the next."""

from __future__ import annotations

from typing import TYPE_CHECKING, NamedTuple, cast
from weakref import WeakKeyDictionary

from svan2d.velement.builder import KeystateBuilder
from svan2d.velement.velement import VElement
from svan2d.velement.velement_group import VElementGroup

if TYPE_CHECKING:
    import drawsvg as dw

    from svan2d.primitive.state.base import State
    from svan2d.velement.velement_group import VElementGroupState
    from svan2d.vscene.vscene import RenderableElement


class _Settled(NamedTuple):
    """An element that has come to rest, from its own time `since` to the end."""

    state: State
    rendered: dw.DrawingElement
    since: float


class _Drawn(NamedTuple):
    """An element as it was last drawn."""

    state: State
    rendered: dw.DrawingElement


class RenderSession:
    """Draws elements, and draws them again only when they look different.

    Give the same session to `to_svg` or `to_drawing` for every frame of a run,
    of one scene or of several. The frames are the same with and without one, in
    whatever order they come. A session only saves the time to draw what an
    earlier frame has already drawn. It is what SkiaContext is for Skia.

    It keeps elements weakly: it may outlive the scenes it has drawn.
    """

    def __init__(self) -> None:
        self._settled: WeakKeyDictionary[RenderableElement, _Settled] = (
            WeakKeyDictionary()
        )
        self._drawn: WeakKeyDictionary[RenderableElement, _Drawn] = WeakKeyDictionary()

    def state_at(self, element: RenderableElement, t: float) -> State | None:
        """The element's state when its scene is at `t`."""
        settled = self._settled_at(element, t)
        return settled.state if settled is not None else element.get_frame(t)

    def render(
        self, element: RenderableElement, state: State, t: float, drawing: dw.Drawing
    ) -> dw.DrawingElement | None:
        """The element drawn in `state`, its state_at `t`, for `drawing`.

        Only a render that adds no defs to its drawing is kept: one that does
        (clip, mask, filter, shape with holes) refers to them by ID, and another
        drawing doesn't have them.
        """
        settled = self._settled_at(element, t)
        if settled is not None:
            return settled.rendered

        rendered = self._drawn_in(element, state)
        if rendered is None:
            num_defs = len(drawing.other_defs)
            if isinstance(element, VElementGroup):
                rendered = element.render_state(
                    cast("VElementGroupState", state), drawing, t=t
                )
            else:
                rendered = element.render_state(state, drawing=drawing)
            if rendered is None or len(drawing.other_defs) != num_defs:
                self._drawn.pop(element, None)
                return rendered

        # What a VElement looks like is all in its state. A group's children
        # move without it, and an element of another class may do as it likes.
        if isinstance(element, VElement):
            self._drawn[element] = _Drawn(state, rendered)
        if isinstance(element, KeystateBuilder) and state.is_final:
            self._settled[element] = _Settled(state, rendered, element._local_time(t))
        return rendered

    def _settled_at(self, element: RenderableElement, t: float) -> _Settled | None:
        """How the element has settled, if it has by `t`.

        That holds from the time it was found out to the end of the timeline;
        any other time is evaluated as if nothing had been rendered before.
        """
        settled = self._settled.get(element)
        if settled is None:
            return None
        return settled if settled.since <= element._local_time(t) <= 1.0 else None

    def _drawn_in(
        self, element: RenderableElement, state: State
    ) -> dw.DrawingElement | None:
        """The element as last drawn, if that was in the same state."""
        drawn = self._drawn.get(element)
        if drawn is not None and (state is drawn.state or state == drawn.state):
            return drawn.rendered
        return None
