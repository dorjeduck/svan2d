"""What an element shows at each time, compiled from its description."""

from __future__ import annotations

from abc import ABC, abstractmethod
from dataclasses import replace
from typing import TYPE_CHECKING, Any, Callable, Sequence

from svan2d.transition.easing_resolver import EasingResolver
from svan2d.transition.interpolation_engine import InterpolationEngine
from svan2d.velement.state_interpolator import StateInterpolator

if TYPE_CHECKING:
    from svan2d.primitive.state.base import State
    from svan2d.velement.keystate import KeyState
    from svan2d.velement.transition import EasingFunction


class Timeline(ABC):
    """An element's state over time.

    Compiled once from the element's description (BuilderState.compile) and
    never changed by what it is asked: the state depends on the time alone, in
    whatever order the times come. The last state is remembered, since a frame
    asks for it more than once: to sort, to see what has settled, to draw.
    """

    _last: tuple[float, State | None] | None = None

    def state_at(self, t: float) -> State | None:
        """The state at the element's own time `t`, None where it doesn't exist."""
        last = self._last
        if last is None or last[0] != t:
            last = self._last = (t, self._work_out(t))
        return last[1]

    @property
    @abstractmethod
    def keystates(self) -> Sequence[KeyState]:
        """The keystates, all with their times; empty if there are none."""

    @property
    @abstractmethod
    def is_animatable(self) -> bool:
        """Whether the state can differ from one time to another."""

    @abstractmethod
    def _work_out(self, t: float) -> State | None:
        """The state at `t`, for state_at."""


class KeystateTimeline(Timeline):
    """Interpolates between keystates, with a timeline of their own for some fields."""

    def __init__(
        self,
        keystates: list[KeyState],
        attribute_timelines: dict[str, list],
        attribute_easing: dict[str, EasingFunction] | None = None,
    ) -> None:
        easing_resolver = EasingResolver(attribute_easing)
        self.interpolator = StateInterpolator(
            keystates=keystates,
            attribute_timelines=attribute_timelines,
            easing_resolver=easing_resolver,
            interpolation_engine=InterpolationEngine(easing_resolver),
        )

    @property
    def keystates(self) -> Sequence[KeyState]:
        return self.interpolator.keystates

    @property
    def is_animatable(self) -> bool:
        return len(self.keystates) > 1 or bool(self.interpolator.attribute_timelines)

    def _work_out(self, t: float) -> State | None:
        return self.interpolator.get_state_at_time(t)


class FrameFnTimeline(Timeline):
    """Asks a function for every state.

    The function is given the state `beneath` has at the time, where there are
    keystates beneath it, and `base_state` where there are none.
    """

    def __init__(
        self,
        frame_fn: Callable[[Any, float], State | None],
        base_state: Any = None,
        beneath: KeystateTimeline | None = None,
    ) -> None:
        self._frame_fn = frame_fn
        self._base_state = base_state
        self._beneath = beneath

    @property
    def keystates(self) -> Sequence[KeyState]:
        return () if self._beneath is None else self._beneath.keystates

    @property
    def is_animatable(self) -> bool:
        return True

    def _work_out(self, t: float) -> State | None:
        if self._beneath is None:
            return self._frame_fn(self._base_state, t)
        state = self._beneath.state_at(t)
        if state is None:
            return None
        # The keystates have come to rest, but the function may go on.
        if state.is_final:
            state = replace(state, is_final=False)
        return self._frame_fn(state, t)
