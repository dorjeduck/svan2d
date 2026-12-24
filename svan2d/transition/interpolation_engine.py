"""State and value interpolation engine"""

import logging
from dataclasses import replace
from typing import Any, Callable

from svan2d.core.interpolatable import Interpolatable
from svan2d.core.point2d import Point2D
from svan2d.core.scalar_functions import angle, lerp, step
from svan2d.path import SVGPath
from svan2d.primitive.state.base import State
from svan2d.primitive.vertex.vertex_contours import VertexContours
from svan2d.transition.easing_resolver import EasedT, scalar_t
from svan2d.transition.interpolators import VertexContoursInterpolator
from svan2d.transition.path_morpher import PathMorpher
from svan2d.transition.state_transition import StateListTransition, StateTransition

logger = logging.getLogger(__name__)


# Sentinel for "this helper didn't handle the value"
_NOT_HANDLED = object()


def _as_states(value: Any) -> list[State] | None:
    """The states of a field that takes a list, one state or None; None if it
    holds something else."""
    if value is None:
        return []
    if isinstance(value, State):
        return [value]
    if isinstance(value, list) and all(isinstance(item, State) for item in value):
        return value
    return None


class InterpolationEngine:
    """Handles interpolation of single values, and knows the way between states."""

    def __init__(self, easing_resolver):
        """
        Initialize the interpolation engine.

        Args:
            easing_resolver: EasingResolver instance for determining easing functions
        """
        self.easing_resolver = easing_resolver

        # Specialized interpolators
        self._vertex_contours_interpolator = VertexContoursInterpolator()
        self._path_morpher = PathMorpher()

    @staticmethod
    def _is_angle(state: State, field_name: str) -> bool:
        """Whether the state blends this field the short way round."""
        field = state.__dataclass_fields__.get(field_name)
        return field is not None and state.is_angle(field)

    def _interpolate_state_fade(
        self, start_value: Any, end_value: Any, scalar_t: float
    ) -> Any:
        """Handle State <-> None transitions (fade in/out).

        Returns _NOT_HANDLED if the values aren't State/None pairs.
        """
        if isinstance(start_value, State) and end_value is None:
            start_opacity = (
                start_value.opacity if start_value.opacity is not None else 1.0
            )
            return replace(start_value, opacity=lerp(start_opacity, 0.0, scalar_t))
        if start_value is None and isinstance(end_value, State):
            end_opacity = end_value.opacity if end_value.opacity is not None else 1.0
            return replace(end_value, opacity=lerp(0.0, end_opacity, scalar_t))
        return _NOT_HANDLED

    def transition_between(
        self,
        start_value: Any,
        end_value: Any,
        mapper: Any | None = None,
        vertex_aligner: Any | None = None,
    ) -> StateTransition | StateListTransition | None:
        """The way between two states or two lists of states, None for other
        values. Beside a list, a state stands for a list of one, None for an
        empty one."""
        if isinstance(start_value, list) or isinstance(end_value, list):
            starts, ends = _as_states(start_value), _as_states(end_value)
            if starts is None or ends is None:
                return None
            return StateListTransition(self, starts, ends, mapper, vertex_aligner)
        if isinstance(start_value, State) and isinstance(end_value, State):
            return StateTransition(
                self,
                start_value,
                end_value,
                mapper=mapper,
                vertex_aligner=vertex_aligner,
            )
        return None

    def interpolate_value(
        self,
        start_state: State,
        end_state: State,
        field_name: str,
        start_value: Any,
        end_value: Any,
        eased_t: EasedT,
        segment_interpolation_config: dict[str, Callable] | None = None,
        mapper: Any | None = None,
        vertex_aligner: Any | None = None,
        exact_rotation: bool = False,
    ) -> Any:
        """
        Interpolate a single value.

        Who blends a value depends on what the blend has to know:
        - a transition of their own: states and lists of states. It is worth
          keeping if more than one frame asks (``transition_between``)
        - the engine: aligned contours
        - a custom function given for the field
        - the state (``State.interpolate_field``), when its other fields matter
        - the value itself (``Interpolatable``)
        - the engine: numbers and angles (``exact_rotation``), points (an easing
          per axis) and paths (the state's morph method)

        Everything else switches at t=0.5.
        """
        t = scalar_t(eased_t)

        transition = self.transition_between(
            start_value, end_value, mapper, vertex_aligner
        )
        if transition is not None:
            return transition.at(t)

        # VertexContours interpolation (aligned vertices for morphing)
        if (
            field_name == "_aligned_contours"
            and isinstance(start_value, VertexContours)
            and isinstance(end_value, VertexContours)
        ):
            return self._vertex_contours_interpolator.interpolate(
                start_state,
                end_state,
                start_value,
                end_value,
                t,
            )

        # Custom interpolation function override (for any leaf-value field type)
        if (
            segment_interpolation_config is not None
            and field_name in segment_interpolation_config
        ):
            custom_func = segment_interpolation_config[field_name]
            return custom_func(start_value, end_value, t)

        # A field the state blends itself
        result = start_state.interpolate_field(
            end_state, field_name, start_value, end_value, t
        )
        if result is not NotImplemented:
            return result

        # A value that blends itself
        if isinstance(start_value, Interpolatable) and isinstance(
            end_value, Interpolatable
        ):
            return start_value.interpolate(end_value, t)

        # Numbers, angles the short way round; Python counts booleans as numbers
        if (
            isinstance(start_value, (int, float))
            and isinstance(end_value, (int, float))
            and not isinstance(start_value, bool)
            and not isinstance(end_value, bool)
        ):
            if not exact_rotation and self._is_angle(start_state, field_name):
                return angle(start_value, end_value, t)
            return lerp(start_value, end_value, t)

        # State ↔ None transitions (fade in/out)
        result = self._interpolate_state_fade(start_value, end_value, t)
        if result is not _NOT_HANDLED:
            return result

        # Point2D interpolation, with an easing per axis if there are two
        if isinstance(start_value, Point2D) and isinstance(end_value, Point2D):
            if isinstance(eased_t, tuple):
                tx, ty = eased_t
                return Point2D(
                    lerp(start_value.x, end_value.x, tx),
                    lerp(start_value.y, end_value.y, ty),
                )
            return start_value.lerp(end_value, eased_t)

        # SVG Path interpolation
        if isinstance(start_value, SVGPath) and isinstance(end_value, SVGPath):
            return self._path_morpher.interpolate(
                start_state, start_value, end_value, t
            )

        # Everything else: step function at t=0.5
        return step(start_value, end_value, t)
