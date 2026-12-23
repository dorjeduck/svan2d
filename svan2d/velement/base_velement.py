"""Base element class - minimal abstract interface."""

from __future__ import annotations

from abc import ABC, abstractmethod
from enum import Enum, auto
from typing import TYPE_CHECKING

import drawsvg as dw


class _Unset(Enum):
    """Sentinel for distinguishing 'not provided' from ``None``."""
    UNSET = auto()


_UNSET = _Unset.UNSET

if TYPE_CHECKING:
    from svan2d.primitive.state.base import State


class BaseVElement(ABC):
    """Abstract base class for all animatable elements.

    Provides the minimal interface that all VElement types must implement.
    Animation logic has been extracted to:
    - KeystateBuilder: Builder pattern mixin
    - StateInterpolator: State interpolation
    - VertexAligner: Vertex morphing alignment
    - AttributeTimelineResolver: Per-field timelines
    """

    @abstractmethod
    def render(self) -> dw.DrawingElement | None:
        """Render the element in its initial state (static rendering)."""
        pass

    @abstractmethod
    def render_at_frame_time(
        self, t: float, drawing: dw.Drawing | None = None
    ) -> dw.DrawingElement | None:
        """Render the element at a specific animation time."""
        pass

    @abstractmethod
    def render_state(
        self,
        state: State,
        drawing: dw.Drawing | None = None,
        *,
        t: float,
    ) -> dw.DrawingElement | None:
        """Render a state get_frame gave, without working it out again.

        `t` is the time it was given for, for an element whose state doesn't say
        all of what it looks like, as a group's says nothing of its children.
        """
        pass

    @abstractmethod
    def is_animatable(self) -> bool:
        """Check if this element can be animated."""
        pass

    @abstractmethod
    def get_frame(self, t: float) -> "State | None":
        """Get the interpolated state at a specific time."""
        pass

    def _local_time(self, t: float) -> float:
        """The time this element is evaluated at when its scene or group is at `t`."""
        return t


def require_element(value: object) -> BaseVElement:
    """The value, if it is an element.

    Raises:
        TypeError: If it isn't, naming what it is
    """
    if isinstance(value, BaseVElement):
        return value
    raise TypeError(
        "an element must be a VElement or VElementGroup "
        f"(or another BaseVElement), got {describe(value)}"
    )


def describe(value: object) -> str:
    """What a value is, for an error message."""
    if isinstance(value, type):
        return f"the class {value.__name__}"
    return type(value).__name__
