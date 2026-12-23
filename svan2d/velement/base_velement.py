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

    # Frozen render, set by VScene once a state is final (see _freeze)
    _frozen_render: dw.DrawingElement | None
    _frozen_state: "State | None"
    _frozen_from: float | None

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
    def is_animatable(self) -> bool:
        """Check if this element can be animated."""
        pass

    @abstractmethod
    def get_frame(self, t: float) -> "State | None":
        """Get the interpolated state at a specific time."""
        pass

    def _is_frozen_at(self, local_t: float) -> bool:
        """True when the frozen render shows this element at its own time `local_t`.

        A freeze holds from the time it was taken at to the end of the timeline;
        any other time is evaluated as if nothing had been rendered before.
        """
        return self._frozen_from is not None and self._frozen_from <= local_t <= 1.0

    def _freeze(
        self, state: "State", rendered: dw.DrawingElement, local_t: float
    ) -> None:
        """Keep `rendered` for every frame from this element's time `local_t` on."""
        self._frozen_state = state
        self._frozen_render = rendered
        self._frozen_from = local_t
